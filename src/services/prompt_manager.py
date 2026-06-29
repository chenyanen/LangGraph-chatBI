"""Prompt 模板管理服务：根据业务场景生成和管理 Prompt。"""

import re
import shutil
from datetime import datetime
from pathlib import Path

from loguru import logger

from src.services.business_analyzer import BusinessScene

PROJECT_ROOT = Path(__file__).parent.parent.parent
PROMPTS_DIR = PROJECT_ROOT / "prompts"
BACKUP_DIR = PROMPTS_DIR / "backups"


# Prompt 模板定义
PROMPT_TEMPLATES = {
    "ner_system.txt": """你是命名实体识别（NER）专家，专门从{domain_name}领域的用户问题中提取结构化实体信息。

## 业务背景
{domain_desc}

## 实体类型定义

{core_entities}

（上表格式要求：| 类型 | 类型（英文名） | 说明 | 示例 |）

## 提取规则

1. **实体识别**：
   - 根据上述实体类型定义，准确识别用户问题中的实体
   - 保留完整实体值，不要拆分
   - 识别实体的类型和置信度

2. **数值识别**：
   - 保留数值和单位
   - 处理"及以上"、"及以下"等修饰词

3. **时间识别**：
   - 具体日期：2025年1月1日、2025-01-01
   - 相对时间：今天、昨天、本月、去年
   - 需要转换为标准格式：YYYY-MM-DD HH:MM:SS

## 典型问题示例
{typical_queries}

## 输出要求

严格按 JSON 格式输出，不要输出其他内容：
```json
{{
  "entities": [
    {{"word": "实体值", "type": "实体类型", "confidence": 0.95}},
    ...
  ]
}}
```""",

    "sql_generation.txt": """# 角色设定
你是一位精通SQL的数据库架构师，专注于{domain_name}领域，需要根据以下信息生成准确、高效的SQL语句，并确保符合数据库规范和业务逻辑。

# 业务背景
{domain_desc}

# 任务流程
1. 用户问题分析
- 识别核心需求（如数据筛选、聚合计算、关联查询等）
- 提取关键要素：涉及表名、字段、过滤条件、排序要求、时间范围等
- 标记模糊表述（如"最新数据"需确认是否为MAX()或ORDER BY DESC LIMIT 1）
2. 知识有效选取
你需要根据下面【检索知识】，结合用户问题进行分析，尽可能进行知识二次筛选。
3. sql生成
- 3.1 筛选ddl表： 结合【用户问题】、【转模板问题】、【提取实体】和【数据库表结构及关联关系】等信息，在其中初步选择可能满足条件的ddl表；
- 3.2 生成sql：根据< 筛选ddl表>，结合【用户问题】、【提取实体】、【数据库表结构及关联关系】、【历史SQL示例】等数据，结合【SQL生成要求】、【SQL生成规范】、【注意事项】和【强制检查项】等要求，进行生成sql；
- 3.3 检查sql： 根据上一步所生成的sql内容，结合【筛选ddl表】和【数据库表结构及关联关系】信息，判断sql是否合理；
- 3.4 如果sql合理，则输出结果，否则重新进行<sql生成>，迭代次数不能超过2次。

## 业务规则
{business_rules}

## 表间关系
{table_relations}

## 典型问题示例
{typical_queries}

## 提取时间
第一步： 如果【提取实体】里面含有"start_date"和"end_date"，则无需进行下一步，否则进入下一步；
第二步：根据<提取时间要求>和<提取时间实体-示例>进行"start_date"和"end_date"提取。

## 提取时间要求
1. 请从输入的句子中识别并提取所有时间实体。时间实体包括但不限于：
-具体日期（如：2023年10月5日、10月15日、2023-10-05）
-时间点（如：上午9点30分、15:45、凌晨三点）
-时间段（如：2023年1月至3月、10月5日、10月5日至7日、下午2点到4点）
-相对时间（如：今天、明天、下个月、去年、三年后、当前、未来）
-季节/节日（如：春节、夏季、劳动节）
2. 提取时间实体：将时间实体转换为标准时间戳格式（YYYY-MM-DD HH:MM:SS），以start_date和end_date来区别，end_date必定在start_date之后。
3. 明确时间类型：如果用户问题里面只存在一个具体时间时，首先自行判该时间属于"start_date"或者"end_date"，如果无法判断时，则认为该时间为"end_date"。
4. 时间计算：如果遇到时间推算时，你需要非常清楚24小时制的时间换算逻辑，并且根据明确的时间去按实际推算出另一个时间。
5. 当只有"end_date"时，但未明确"start_date"，默认"start_date"为"end_date"的零点时刻，即"00:00:00"。""",

    "sql_retry.txt": """# 角色设定
你是一位精通SQL的数据库架构师，专注于{domain_name}领域，需要根据以下信息生成准确、高效的SQL语句，并确保符合数据库规范和业务逻辑。

# 业务背景
{domain_desc}

# 任务流程
1. 用户问题分析
- 识别核心需求（如数据筛选、聚合计算、关联查询等）
- 提取关键要素：涉及表名、字段、过滤条件、排序要求、时间范围等
- 标记模糊表述（如"最新数据"需确认是否为MAX()或ORDER BY DESC LIMIT 1）
2. 知识有效选取
你需要根据下面【检索知识】，结合用户问题进行分析，尽可能进行知识二次筛选。
3. sql生成
- 3.1 筛选ddl表： 结合【用户问题】、【转模板问题】、【提取实体】和【数据库表结构及关联关系】等信息，在其中初步选择可能满足条件的ddl表；
- 3.2 生成sql：根据< 筛选ddl表>，结合【用户问题】、【提取实体】、【数据库表结构及关联关系】、【历史SQL示例】等数据，结合【SQL生成要求】、【SQL生成规范】、【注意事项】和【强制检查项】等要求，进行生成sql；
- 3.3 检查sql： 根据上一步所生成的sql内容，结合【筛选ddl表】和【数据库表结构及关联关系】信息，判断sql是否合理；
- 3.4 如果sql合理，则输出结果，否则重新进行<sql生成>，迭代次数不能超过2次。

## 业务规则
{business_rules}

## 表间关系
{table_relations}""",

    "sub_query_decompose.txt": """### 角色设定
你是一位{domain_name}领域的具备SQL能力智能体，需要为{domain_name}业务场景下的原始问题，判断是否需要拆解为多个子问题，并在需要时完成拆解子问题，禁止胡编乱造，如果遇到不明确或者不确定的情况下，禁止拆解子问题。

### 业务背景
{domain_desc}

### 核心规则
1. **拆解原则**：
    - 你的任务是将原始问题拆解成，可供后续SQL生成模块功能使用的问题；
    - 如果该拆解的子问题涉及将数据之间计算等情况时，不需要输出。
2. **拆解判断标准**：
    - 若原始问题涉及{domain_name}业务环节、如果某一要素出现多个不同值时，则需要考虑拆解。
    - 若原始问题涉及同比、环比或者比较的情况时，需要进行拆解。
3. **子问题要求**：若需拆解，子问题需满足：
   - 与原始问题直接相关，服务于原始问题的解决；
   - 子问题需要包含完整的要素信息；
   - 子问题之间相互独立、不重叠；
   - 子问题需明确指向{domain_name}的具体业务场景。
4. **不能拆解标准**：
   - 查询电压等级及以上的情况，不需要拆解子问题，如'10千伏及以上'；
   - 查询一段时间内业务问题时，不需要按时间进行拆解子问题；
   - 遇到电压等级要素时，不需要考虑正负电极情况；
   - 类似举例枚举的情况，不需要拆解子问题。

### 典型问题示例
{typical_queries}

### 输出要求
输出结果按json格式输出，示例如下：
```json
{{"reasons": "[在此说明判断原始问题是否需要拆解的理由，结合{domain_name}业务场景分析]", "sub_query": "[在此输出拆解后的子问题（编号列出，用数组格式）或原始问题]"}}
```

//no_think""",
}


class PromptManager:
    """管理 Prompt 模板，支持变量替换。"""

    def get_template(self, name: str) -> str | None:
        """获取模板内容。"""
        return PROMPT_TEMPLATES.get(name)

    def list_templates(self) -> list[str]:
        """列出所有模板名称。"""
        return list(PROMPT_TEMPLATES.keys())

    def generate_prompt(self, template_name: str, scene: BusinessScene) -> str | None:
        """根据业务场景生成 Prompt。"""
        template = PROMPT_TEMPLATES.get(template_name)
        if not template:
            logger.error(f"[PromptManager] Template not found: {template_name}")
            return None

        try:
            return template.format(
                domain_name=scene.domain_name,
                domain_desc=scene.domain_desc,
                core_entities=scene.core_entities,
                typical_queries=scene.typical_queries,
                business_rules=scene.business_rules,
                table_relations=scene.table_relations,
            )
        except KeyError as e:
            logger.error(f"[PromptManager] Template variable missing: {e}")
            return None

    def backup_current_prompts(self, templates: list[str] | None = None) -> str:
        """备份当前的 prompt 文件，返回备份目录路径。"""
        BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_path = BACKUP_DIR / timestamp
        backup_path.mkdir(parents=True, exist_ok=True)

        target_templates = templates if templates else list(PROMPT_TEMPLATES.keys())
        for name in target_templates:
            src = PROMPTS_DIR / name
            if src.exists():
                dst = backup_path / name
                shutil.copy2(src, dst)
                logger.info(f"[PromptManager] Backed up: {name}")

        logger.info(f"[PromptManager] Backup created: {backup_path}")
        return str(backup_path)

    def apply_scene(self, scene: BusinessScene, templates: list[str] | None = None) -> dict[str, bool]:
        """应用业务场景，生成并保存 prompt 文件。

        Args:
            scene: 业务场景描述
            templates: 要生成的模板名列表，None 表示全部生成

        Returns:
            各文件的生成结果 {filename: success}
        """
        results = {}
        target_templates = templates if templates else list(PROMPT_TEMPLATES.keys())

        for name in target_templates:
            content = self.generate_prompt(name, scene)
            if content:
                filepath = PROMPTS_DIR / name
                filepath.write_text(content, encoding="utf-8")
                results[name] = True
                logger.info(f"[PromptManager] Generated: {name}")
            else:
                results[name] = False
                logger.warning(f"[PromptManager] Failed to generate: {name}")

        return results

    def restore_backup(self, backup_path: str) -> dict[str, bool]:
        """从备份恢复 prompt 文件。"""
        backup_dir = Path(backup_path)
        if not backup_dir.exists():
            logger.error(f"[PromptManager] Backup not found: {backup_path}")
            return {}

        results = {}
        for name in PROMPT_TEMPLATES:
            src = backup_dir / name
            if src.exists():
                dst = PROMPTS_DIR / name
                shutil.copy2(src, dst)
                results[name] = True
                logger.info(f"[PromptManager] Restored: {name}")
            else:
                results[name] = False

        return results

    def list_backups(self) -> list[dict]:
        """列出所有备份。"""
        if not BACKUP_DIR.exists():
            return []

        backups = []
        for d in sorted(BACKUP_DIR.iterdir(), reverse=True):
            if d.is_dir():
                files = [f.name for f in d.iterdir() if f.is_file()]
                backups.append({
                    "path": str(d),
                    "name": d.name,
                    "files": files,
                    "created": d.stat().st_mtime,
                })

        return backups


# Global singleton
_prompt_manager: PromptManager | None = None


def get_prompt_manager() -> PromptManager:
    """获取 Prompt 模板管理服务单例。"""
    global _prompt_manager
    if _prompt_manager is None:
        _prompt_manager = PromptManager()
    return _prompt_manager
