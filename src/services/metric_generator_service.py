"""指标生成服务：根据 DDL 和业务文档自动生成基础指标和复合指标。"""

import asyncio
import re
import shutil
from pathlib import Path
from datetime import datetime

import yaml
from loguru import logger

from src.services.llm_service import get_llm
from src.services.sql_pair_service import get_sql_pair_service
from src.services.task_progress import get_progress

PROJECT_ROOT = Path(__file__).parent.parent.parent
DDL_DIR = PROJECT_ROOT / "data" / "ddl"
DOC_DIR = PROJECT_ROOT / "data" / "doc"
METRICS_DIR = PROJECT_ROOT / "data" / "metrics"
METRICS_BACKUP_DIR = PROJECT_ROOT / "data" / "metrics" / "backup"
EXAMPLE_DIR = PROJECT_ROOT / "data" / "metrics_example"


def _backup_if_exists(file_path: Path) -> bool:
    """如果指标文件已存在，备份到 backup 目录。返回是否执行了备份。"""
    if not file_path.exists():
        return False
    backup_dir = file_path.parent / "backup"
    backup_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_name = f"{file_path.stem}_{timestamp}{file_path.suffix}"
    backup_path = backup_dir / backup_name
    shutil.copy2(file_path, backup_path)
    logger.info(f"[MetricGenerator] Backed up: {file_path.name} -> {backup_path.name}")
    return True


class MetricGeneratorService:
    """根据 DDL 和业务文档生成指标。"""

    def _load_all_ddls(self) -> dict[str, str]:
        """加载所有 DDL 文件内容。"""
        ddls = {}
        if not DDL_DIR.exists():
            return ddls
        for f in sorted(DDL_DIR.iterdir()):
            if f.is_file() and f.suffix.lower() in (".txt", ".sql"):
                content = f.read_text(encoding="utf-8")
                table_name = self._extract_table_name(content)
                if table_name:
                    ddls[table_name] = content
                else:
                    ddls[f.stem] = content
        return ddls

    def _load_all_docs(self) -> dict[str, str]:
        """加载所有业务文档内容。"""
        docs = {}
        if not DOC_DIR.exists():
            return docs
        for f in sorted(DOC_DIR.iterdir()):
            if f.is_file() and f.suffix.lower() == ".txt":
                content = f.read_text(encoding="utf-8")
                docs[f.stem] = content
        return docs

    def _load_sql_pairs(self) -> list[dict]:
        """加载所有 SQL 模板对。"""
        svc = get_sql_pair_service()
        return svc.load_all()

    def _load_example_metrics(self) -> tuple[str, str]:
        """加载指标样例。"""
        basic_example = ""
        composite_example = ""

        # 加载基础指标样例
        if EXAMPLE_DIR.exists():
            basic_dir = EXAMPLE_DIR / "basic"
            if basic_dir.exists():
                for f in basic_dir.glob("*.yaml"):
                    basic_example += f.read_text(encoding="utf-8") + "\n\n"

            composite_dir = EXAMPLE_DIR / "composite"
            if composite_dir.exists():
                for f in composite_dir.glob("*.yaml"):
                    composite_example += f.read_text(encoding="utf-8") + "\n\n"

        # 如果没有 metrics_example，尝试从 metrics 目录加载
        if not basic_example and METRICS_DIR.exists():
            basic_dir = METRICS_DIR / "basic"
            if basic_dir.exists():
                for f in basic_dir.glob("*.yaml"):
                    basic_example += f.read_text(encoding="utf-8") + "\n\n"

            composite_dir = METRICS_DIR / "composite"
            if composite_dir.exists():
                for f in composite_dir.glob("*.yaml"):
                    composite_example += f.read_text(encoding="utf-8") + "\n\n"

        return basic_example, composite_example

    def _extract_table_name(self, ddl_content: str) -> str | None:
        """从 DDL 内容中提取表名。"""
        match = re.search(r'CREATE\s+TABLE\s+`?(\w+)`?', ddl_content, re.IGNORECASE)
        return match.group(1) if match else None

    async def generate_async(self) -> str:
        """异步生成指标，返回任务 ID 供前端轮询。"""
        progress = get_progress()
        task_id = progress.create("generate_metrics", [
            "加载 DDL、业务文档和 SQL 模板对",
            "调用 LLM 生成指标",
            "保存指标文件",
        ])

        asyncio.create_task(self._run_generate_task(task_id))
        return task_id

    async def _run_generate_task(self, task_id: str):
        """后台执行指标生成任务。"""
        progress = get_progress()
        try:
            # Step 0: 加载数据（create 时已设置 step_message）
            all_ddls = self._load_all_ddls()
            if not all_ddls:
                progress.fail(task_id, "未找到 DDL 文件")
                return

            progress.update_step_message(task_id, f"已加载 {len(all_ddls)} 个 DDL 文件，正在加载业务文档和 SQL 模板对...")
            all_docs = self._load_all_docs()
            sql_pairs = self._load_sql_pairs()
            basic_example, composite_example = self._load_example_metrics()

            ddl_summary = "\n\n".join([
                f"### 表: {name}\n{ddl[:800]}" for name, ddl in all_ddls.items()
            ])
            doc_summary = ""
            if all_docs:
                doc_summary = "\n\n".join([
                    f"### 文档: {name}\n{content[:500]}" for name, content in all_docs.items()
                ])
            sql_pairs_summary = ""
            if sql_pairs:
                sql_pairs_summary = "\n\n".join([
                    f"### 问题: {p.get('question', '')}\nSQL: {p.get('template_sql', '')[:500]}"
                    for p in sql_pairs
                ])

            # Step 1: 调用 LLM
            progress.next_step(task_id)
            result = await self._call_llm_generate(
                ddl_summary, doc_summary, sql_pairs_summary, basic_example, composite_example
            )

            if "error" in result:
                progress.fail(task_id, result["error"])
                return

            # Step 2: 保存文件
            progress.next_step(task_id)
            result = self._save_metrics(result)

            progress.finish(task_id, result=result,
                          message=f"业务场景: {result.get('domain_name', '未知')}, "
                                  f"基础指标 {len(result.get('basic_metrics', []))} 个, "
                                  f"复合指标 {len(result.get('composite_metrics', []))} 个")

        except Exception as e:
            logger.error(f"[MetricGenerator] Async task failed: {e}")
            progress.fail(task_id, str(e))

    async def generate(self) -> dict:
        """生成基础指标和复合指标。

        Returns:
            {
                "domain_name": "业务场景名称",
                "basic_metrics": [...],
                "composite_metrics": [...],
                "basic_file": "保存的文件路径",
                "composite_file": "保存的文件路径",
            }
        """
        # 加载所有 DDL、文档和 SQL 模板对
        all_ddls = self._load_all_ddls()
        all_docs = self._load_all_docs()
        sql_pairs = self._load_sql_pairs()
        basic_example, composite_example = self._load_example_metrics()

        if not all_ddls:
            logger.warning("[MetricGenerator] No DDL files found")
            return {"error": "未找到 DDL 文件"}

        # 构建 DDL 摘要
        ddl_summary = "\n\n".join([
            f"### 表: {name}\n{ddl[:800]}" for name, ddl in all_ddls.items()
        ])

        # 构建文档摘要
        doc_summary = ""
        if all_docs:
            doc_summary = "\n\n".join([
                f"### 文档: {name}\n{content[:500]}" for name, content in all_docs.items()
            ])

        # 构建 SQL 模板对摘要
        sql_pairs_summary = ""
        if sql_pairs:
            sql_pairs_summary = "\n\n".join([
                f"### 问题: {p.get('question', '')}\nSQL: {p.get('template_sql', '')[:500]}"
                for p in sql_pairs
            ])

        # 调用 LLM 生成指标
        result = await self._call_llm_generate(
            ddl_summary, doc_summary, sql_pairs_summary, basic_example, composite_example
        )

        return result

    async def _call_llm_generate(
        self,
        ddl_summary: str,
        doc_summary: str,
        sql_pairs_summary: str,
        basic_example: str,
        composite_example: str,
    ) -> dict:
        """调用 LLM 生成指标。"""
        from langchain_core.messages import HumanMessage

        prompt = f"""你是一个业务指标分析专家。请根据以下数据库表结构、业务文档和 SQL 查询示例，生成业务指标。

## 数据库表结构
{ddl_summary}

{"## 业务文档" + chr(10) + doc_summary if doc_summary else ""}

{"## SQL 查询示例（用户问题与对应的 SQL 模板）" + chr(10) + sql_pairs_summary if sql_pairs_summary else ""}

## 基础指标样例
{basic_example if basic_example else "暂无样例"}

## 复合指标样例
{composite_example if composite_example else "暂无样例"}

## 输出要求
请以 JSON 格式输出生成的指标，包含以下字段：

```json
{{
  "domain_name": "业务场景名称（2-4个字）",
  "basic_metrics": [
    {{
      "name": "指标名称",
      "description": "指标描述",
      "table": "关联表名",
      "formula": "SQL聚合公式（如 COUNT(DISTINCT id)）",
      "conditions": ["过滤条件1", "过滤条件2"],
      "unit": "单位",
      "dimensions": ["维度1", "维度2"]
    }}
  ],
  "composite_metrics": [
    {{
      "name": "指标名称",
      "description": "指标描述",
      "formula": "{{基础指标A}} / {{基础指标B}} * 100",
      "dependencies": ["依赖的基础指标1", "依赖的基础指标2"],
      "unit": "单位",
      "dimensions": ["维度1", "维度2"]
    }}
  ]
}}
```

## 注意事项
1. 基础指标的 formula 必须是有效的 SQL 聚合表达式
2. 基础指标的 table 必须是实际存在的表名
3. 复合指标的 dependencies 必须引用上面生成的基础指标名称
4. 每个指标都要有明确的业务含义
5. 生成 5-10 个基础指标，3-5 个复合指标
6. dimensions 从实际表字段中提取（如 region、voltage_level、date 等）

请直接输出 JSON，不要输出其他内容："""

        try:
            llm = get_llm(temperature=0.3)
            response = await llm.ainvoke([HumanMessage(content=prompt)])
            text = response.content if hasattr(response, "content") else str(response)

            # 解析 JSON
            result = self._parse_response(text)

            # 保存到文件
            if "error" not in result:
                result = self._save_metrics(result)

            logger.info(f"[MetricGenerator] Generated: domain={result.get('domain_name')}, "
                       f"basic={len(result.get('basic_metrics', []))}, "
                       f"composite={len(result.get('composite_metrics', []))}")
            return result

        except Exception as e:
            logger.error(f"[MetricGenerator] LLM generation failed: {e}")
            return {"error": str(e)}

    def _parse_response(self, text: str) -> dict:
        """解析 LLM 响应。"""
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
            logger.warning("[MetricGenerator] No JSON found in response")
            return {"error": "无法解析 LLM 响应"}

        try:
            data = json.loads(json_str)
            return data
        except json.JSONDecodeError as e:
            logger.error(f"[MetricGenerator] JSON parse error: {e}")
            return {"error": f"JSON 解析错误: {e}"}

    def _save_metrics(self, data: dict) -> dict:
        """保存指标到 YAML 文件。"""
        domain_name = data.get("domain_name", "未命名")
        basic_metrics = data.get("basic_metrics", [])
        composite_metrics = data.get("composite_metrics", [])

        # 创建目录
        METRICS_DIR.mkdir(parents=True, exist_ok=True)
        basic_dir = METRICS_DIR / "basic"
        composite_dir = METRICS_DIR / "composite"
        basic_dir.mkdir(parents=True, exist_ok=True)
        composite_dir.mkdir(parents=True, exist_ok=True)

        # 保存基础指标（覆盖前备份已有文件）
        basic_file = None
        if basic_metrics:
            basic_file = basic_dir / f"{domain_name}_指标.yaml"
            _backup_if_exists(basic_file)
            with open(basic_file, "w", encoding="utf-8") as f:
                yaml.dump(basic_metrics, f, allow_unicode=True, default_flow_style=False, sort_keys=False)
            data["basic_file"] = str(basic_file)
            logger.info(f"[MetricGenerator] Saved basic metrics: {basic_file}")

        # 保存复合指标（覆盖前备份已有文件）
        composite_file = None
        if composite_metrics:
            composite_file = composite_dir / f"{domain_name}_复合指标.yaml"
            _backup_if_exists(composite_file)
            with open(composite_file, "w", encoding="utf-8") as f:
                yaml.dump(composite_metrics, f, allow_unicode=True, default_flow_style=False, sort_keys=False)
            data["composite_file"] = str(composite_file)
            logger.info(f"[MetricGenerator] Saved composite metrics: {composite_file}")

        return data


# Global singleton
_metric_generator: MetricGeneratorService | None = None


def get_metric_generator() -> MetricGeneratorService:
    """获取指标生成服务单例。"""
    global _metric_generator
    if _metric_generator is None:
        _metric_generator = MetricGeneratorService()
    return _metric_generator
