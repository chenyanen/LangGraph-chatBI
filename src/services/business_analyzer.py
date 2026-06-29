"""业务场景分析服务：从 Neo4j 图谱读取表结构，识别业务领域并生成 Prompt。"""

import re

import neo4j
from loguru import logger
from pydantic import BaseModel, field_validator

from config.settings import get_settings
from src.services.llm_service import get_llm


class BusinessScene(BaseModel):
    """业务场景描述。"""
    domain_name: str = ""          # 领域名称，如 "电力覆冰监测"
    domain_desc: str = ""          # 领域描述
    core_entities: str = ""        # 核心实体类型定义（markdown 表格）
    typical_queries: str = ""      # 典型问题示例
    business_rules: str = ""       # 业务规则
    table_relations: str = ""      # 表间关系说明

    @field_validator('typical_queries', 'business_rules', 'table_relations', 'core_entities', mode='before')
    @classmethod
    def list_to_str(cls, v):
        if isinstance(v, list):
            return "\n".join(str(item) for item in v)
        return v


class BusinessAnalyzer:
    """从 Neo4j 图谱读取表结构和关系，识别业务场景。"""

    def __init__(self):
        settings = get_settings()
        self.driver = neo4j.GraphDatabase.driver(
            settings.neo4j_uri,
            auth=(settings.neo4j_user, settings.neo4j_password),
            warn_notification_severity=None,
        )
        self.database = "neo4j"

    def _load_graph_schema(self) -> str:
        """从 Neo4j 加载完整的表结构信息（列、注释、关系）。"""
        with self.driver.session(database=self.database) as session:
            # 查询所有表及其列
            result = session.run("""
                MATCH (t:Table)
                OPTIONAL MATCH (t)-[:HAS_COLUMN]->(c:Column)
                RETURN t.name AS table_name,
                       t.comment AS table_comment,
                       collect({
                           name: c.name,
                           data_type: c.data_type,
                           is_nullable: c.is_nullable,
                           default_value: c.default_value,
                           comment: c.comment,
                           ordinal_position: c.ordinal_position
                       }) AS columns
                ORDER BY t.name
            """)
            tables = []
            for record in result:
                table_name = record["table_name"]
                table_comment = record["table_comment"]
                columns = record["columns"]

                # 处理 table_comment（可能是列表）
                if isinstance(table_comment, list):
                    comment_str = "; ".join(c for c in table_comment if c)
                else:
                    comment_str = table_comment or ""

                # 构建表头
                lines = [f"### 表: {table_name}"]
                if comment_str:
                    lines.append(f"表描述: {comment_str}")

                # 构建列信息
                col_lines = []
                sorted_cols = sorted(columns, key=lambda c: c.get("ordinal_position", 0))
                for col in sorted_cols:
                    if not col.get("name"):
                        continue
                    parts = [f"{col['name']} {col.get('data_type', '')}"]
                    if not col.get("is_nullable", True):
                        parts.append("NOT NULL")
                    if col.get("default_value"):
                        parts.append(f"DEFAULT {col['default_value']}")
                    if col.get("comment"):
                        parts.append(f"-- {col['comment']}")
                    col_lines.append("  " + " ".join(parts))

                if col_lines:
                    lines.append("列定义:")
                    lines.extend(col_lines)

                tables.append("\n".join(lines))

            # 查询表间关系（外键、共享列等）
            relations = []
            try:
                rel_result = session.run("""
                    MATCH (t1:Table)-[r:REFERENCES]->(t2:Table)
                    RETURN t1.name AS from_table,
                           r.from_column AS from_column,
                           t2.name AS to_table,
                           r.to_column AS to_column
                """)
                for record in rel_result:
                    relations.append(
                        f"{record['from_table']}.{record['from_column']} → "
                        f"{record['to_table']}.{record['to_column']}"
                    )
            except Exception:
                pass  # REFERENCES 关系不存在时忽略

        # 拼接结果
        schema_text = "\n\n".join(tables)

        if relations:
            schema_text += "\n\n### 表间关系\n" + "\n".join(
                f"- {r}" for r in relations
            )

        return schema_text

    async def analyze(self) -> BusinessScene:
        """分析 Neo4j 图谱中的表结构，返回业务场景描述。"""
        try:
            schema_text = self._load_graph_schema()
        except Exception as e:
            logger.error(f"[BusinessAnalyzer] Failed to load Neo4j schema: {e}")
            return BusinessScene(domain_name="未知业务", domain_desc=f"读取 Neo4j 失败: {e}")

        if not schema_text:
            logger.warning("[BusinessAnalyzer] No tables found in Neo4j")
            return BusinessScene(domain_name="未知业务", domain_desc="Neo4j 中未找到表数据")

        # 调用 LLM 分析业务场景
        return await self._call_llm_analyze(schema_text)

    async def _call_llm_analyze(self, schema_text: str) -> BusinessScene:
        """调用 LLM 分析业务场景。"""
        from langchain_core.messages import HumanMessage

        prompt = f"""你是一个业务分析专家。请根据以下数据库表结构（含列定义、注释和表间关系），分析并识别业务场景。

## 数据库表结构
{schema_text}

## 输出要求
请以 JSON 格式输出分析结果，包含以下字段：

```json
{{
  "domain_name": "业务领域名称（2-4个字，如：电力覆冰、地铁运营、设备管理）",
  "domain_desc": "业务领域描述（100-200字，说明该领域的核心业务和数据范围）",
  "core_entities": "核心实体类型定义（markdown表格格式，必须包含4列：类型、类型（英文名）、说明、示例）",
  "typical_queries": "典型用户问题示例（5-8个，覆盖不同查询场景）",
  "business_rules": "关键业务规则（如：状态码含义、数据有效性规则、常见过滤条件）",
  "table_relations": "主要表间关系说明（哪些表通过什么字段关联）"
}}
```

## 注意事项
1. domain_name 要简洁明了，2-4个字
2. core_entities 必须是 markdown 表格格式，严格包含以下4列：
   | 类型 | 类型（英文名） | 说明 | 示例 |
   - 类型：中文实体类型名称（如：线路、站点、设施）
   - 类型（英文名）：英文标识符，用于程序解析（如：line_name、station_name）
   - 说明：该实体类型的业务含义
   - 示例：1-2个具体例子
   - 根据实际表结构提取所有有意义的实体类型，通常 6-12 个
3. typical_queries 要贴近实际业务场景，5-8个
4. business_rules 要包含重要的业务逻辑
5. table_relations 要说明主要的关联关系

请直接输出 JSON，不要输出其他内容："""

        try:
            llm = get_llm(temperature=0.3)
            response = await llm.ainvoke([HumanMessage(content=prompt)])
            text = response.content if hasattr(response, "content") else str(response)

            # 解析 JSON
            scene = self._parse_response(text)
            logger.info(f"[BusinessAnalyzer] Analyzed domain: {scene.domain_name}")
            return scene

        except Exception as e:
            logger.error(f"[BusinessAnalyzer] LLM analysis failed: {e}")
            return BusinessScene(domain_name="分析失败", domain_desc=str(e))

    def _parse_response(self, text: str) -> BusinessScene:
        """解析 LLM 响应为 BusinessScene。"""
        import json

        # 提取 JSON
        json_str = None

        # 尝试 ```json ... ``` 格式
        m = re.search(r'```json\s*(.*?)\s*```', text, re.DOTALL)
        if m:
            json_str = m.group(1).strip()
        else:
            # 尝试 {...} 格式
            m = re.search(r'(\{.*\})', text, re.DOTALL)
            if m:
                json_str = m.group(1).strip()

        if not json_str:
            logger.warning(f"[BusinessAnalyzer] No JSON found in response")
            return BusinessScene(domain_name="解析失败", domain_desc="无法解析 LLM 响应")

        try:
            data = json.loads(json_str)
            return BusinessScene(
                domain_name=data.get("domain_name", "未知"),
                domain_desc=data.get("domain_desc", ""),
                core_entities=data.get("core_entities", ""),
                typical_queries=data.get("typical_queries", ""),
                business_rules=data.get("business_rules", ""),
                table_relations=data.get("table_relations", ""),
            )
        except json.JSONDecodeError as e:
            logger.error(f"[BusinessAnalyzer] JSON parse error: {e}")
            return BusinessScene(domain_name="解析失败", domain_desc=f"JSON 解析错误: {e}")


# Global singleton
_analyzer: BusinessAnalyzer | None = None


def get_business_analyzer() -> BusinessAnalyzer:
    """获取业务场景分析服务单例。"""
    global _analyzer
    if _analyzer is None:
        _analyzer = BusinessAnalyzer()
    return _analyzer
