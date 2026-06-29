"""语料训练服务：从 SQL 模板对中提取表业务描述，追加到 Neo4j Table.comment。"""

import asyncio
import json
import re
from difflib import SequenceMatcher
from pathlib import Path

import neo4j
from loguru import logger

from config.settings import get_settings
from src.services.task_progress import get_progress
from src.services.sql_pair_service import get_sql_pair_service

PROMPTS_DIR = Path(__file__).parent.parent.parent / "prompts"


class CorpusTrainingService:
    """从 SQL 模板对中提取表的业务描述，写入 Neo4j Table.comment 数组（去重追加）。"""

    def __init__(self):
        settings = get_settings()
        self.driver = neo4j.GraphDatabase.driver(
            settings.neo4j_uri,
            auth=(settings.neo4j_user, settings.neo4j_password),
        )
        self.database = "neo4j"
        self.sql_pair_svc = get_sql_pair_service()

    async def train_async(self) -> str:
        """启动异步训练任务，返回 task_id。"""
        progress = get_progress()
        task_id = progress.create("corpus_training", [
            "加载 SQL 模板对",
            "LLM 提取表业务描述",
            "写入 Neo4j（去重追加）",
        ])
        asyncio.create_task(self._run_train(task_id))
        return task_id

    async def _run_train(self, task_id: str):
        """后台执行训练任务。"""
        progress = get_progress()
        try:
            # Step 1: 加载 SQL 模板对
            pairs = self.sql_pair_svc.load_all()
            if not pairs:
                progress.fail(task_id, "未找到 SQL 模板对")
                return
            progress.next_step(task_id, f"已加载 {len(pairs)} 个模板对")

            # Step 2: 按表名聚合 LLM 提取的描述
            table_descriptions: dict[str, set[str]] = {}
            for i, pair in enumerate(pairs):
                question = pair.get("question", "")
                sql = pair.get("template_sql", "")
                if not sql:
                    continue
                tables = self.sql_pair_svc.extract_tables_from_sql(sql)
                if not tables:
                    continue

                progress.update_step_message(task_id, f"分析模板 {i+1}/{len(pairs)}: {question[:30]}...")
                descriptions = await self._extract_descriptions(question, sql, tables)
                for table, desc in descriptions.items():
                    table_descriptions.setdefault(table, set()).add(desc)

            if not table_descriptions:
                progress.fail(task_id, "未能从模板对中提取到表描述")
                return

            progress.next_step(task_id, f"已提取 {len(table_descriptions)} 张表的描述")

            # Step 3: 写入 Neo4j（去重追加）
            stats = {"tables_updated": 0, "descriptions_added": 0, "descriptions_skipped": 0, "details": []}
            for table_name, new_descs in table_descriptions.items():
                added, skipped, added_descs = self._append_comments(table_name, list(new_descs))
                if added > 0:
                    stats["tables_updated"] += 1
                    stats["details"].append({"table": table_name, "descriptions": added_descs})
                stats["descriptions_added"] += added
                stats["descriptions_skipped"] += skipped

            progress.finish(task_id, result=stats,
                            message=f"更新 {stats['tables_updated']} 张表，"
                                    f"新增 {stats['descriptions_added']} 条描述，"
                                    f"跳过 {stats['descriptions_skipped']} 条重复")
            logger.info(f"[CorpusTraining] Completed: {stats}")

        except Exception as e:
            logger.error(f"[CorpusTraining] Failed: {e}")
            progress.fail(task_id, str(e))

    async def _extract_descriptions(self, question: str, sql: str, tables: list[str]) -> dict[str, str]:
        """用 LLM 提取每个表在此 SQL 场景下的业务描述。"""
        from src.services.llm_service import get_llm
        from langchain_core.messages import SystemMessage, HumanMessage

        prompt_path = PROMPTS_DIR / "corpus_training.txt"
        if not prompt_path.exists():
            logger.warning("[CorpusTraining] Prompt file not found")
            return {}

        prompt_template = prompt_path.read_text(encoding="utf-8")
        user_prompt = prompt_template.format(
            question=question,
            sql=sql,
            tables=", ".join(tables),
        )

        try:
            llm = get_llm(temperature=0.1)
            messages = [
                SystemMessage(content="你是一个数据库业务分析专家。"),
                HumanMessage(content=user_prompt),
            ]
            response = await llm.ainvoke(messages)
            text = response.content if hasattr(response, "content") else str(response)
            if not isinstance(text, str):
                text = str(text)

            return self._parse_response(text, tables)
        except Exception as e:
            logger.error(f"[CorpusTraining] LLM extraction failed: {e}")
            return {}

    def _parse_response(self, text: str, expected_tables: list[str]) -> dict[str, str]:
        """解析 LLM 返回的 JSON，提取表描述。"""
        json_str = None

        # Try ```json ... ``` code block
        m = re.search(r'```json\s*(.*?)\s*```', text, re.DOTALL)
        if m:
            json_str = m.group(1).strip()
        else:
            # Try generic code block
            m = re.search(r'```\s*(\{.*?\})\s*```', text, re.DOTALL)
            if m:
                json_str = m.group(1).strip()
            else:
                # Try to find JSON object
                m = re.search(r'(\{[^{}]*\{[^{}]*\}[^{}]*\}|\{[^{}]*\})', text, re.DOTALL)
                if m:
                    json_str = m.group(1).strip()
                else:
                    m = re.search(r'(\{.*\})', text, re.DOTALL)
                    if m:
                        json_str = m.group(1).strip()

        if not json_str:
            logger.warning(f"[CorpusTraining] No JSON found in LLM response: {text[:300]}")
            return {}

        try:
            data = json.loads(json_str)
            descriptions = data.get("descriptions", data)
            if not isinstance(descriptions, dict):
                return {}

            # Only keep descriptions for tables that were expected
            result = {}
            for table, desc in descriptions.items():
                if table in expected_tables and isinstance(desc, str) and desc.strip():
                    result[table] = desc.strip()
            return result
        except json.JSONDecodeError as e:
            logger.warning(f"[CorpusTraining] JSON parse error: {e}")
            return {}

    def _append_comments(self, table_name: str, new_descs: list[str]) -> tuple[int, int, list[str]]:
        """读取现有 comment，去重追加，写回 Neo4j。返回 (added, skipped, added_descs)。"""
        with self.driver.session(database=self.database) as session:
            # 读取现有 comment
            result = session.run(
                "MATCH (t:Table {name: $name}) RETURN t.comment AS comment",
                name=table_name,
            )
            record = result.single()
            if not record:
                logger.debug(f"[CorpusTraining] Table '{table_name}' not found in Neo4j")
                return 0, 0, []

            existing = record["comment"]
            if not isinstance(existing, list):
                existing = [existing] if existing else []

            # 去重：精确匹配 + 模糊匹配（相似度 > 0.7 视为重复）
            added = 0
            skipped = 0
            added_descs = []
            for desc in new_descs:
                if self._is_duplicate(desc, existing):
                    skipped += 1
                else:
                    existing.append(desc)
                    added_descs.append(desc)
                    added += 1

            if added > 0:
                session.run(
                    "MATCH (t:Table {name: $name}) SET t.comment = $comment",
                    name=table_name, comment=existing,
                )
                logger.info(f"[CorpusTraining] {table_name}: +{added} descriptions, {skipped} skipped")
                for d in added_descs:
                    logger.info(f"  + {d}")

            return added, skipped, added_descs

    def _is_duplicate(self, new_desc: str, existing: list[str]) -> bool:
        """检查新描述是否与已有描述重复（精确或模糊相似度 > 0.7）。"""
        for old_desc in existing:
            if new_desc == old_desc:
                return True
            ratio = SequenceMatcher(None, new_desc, old_desc).ratio()
            if ratio > 0.7:
                logger.debug(f"[CorpusTraining] Fuzzy dup ({ratio:.2f}): '{new_desc[:40]}...' ≈ '{old_desc[:40]}...'")
                return True
        return False

    def close(self):
        self.driver.close()


# 全局单例
_corpus_training_service: CorpusTrainingService | None = None


def get_corpus_training_service() -> CorpusTrainingService:
    """获取语料训练服务单例。"""
    global _corpus_training_service
    if _corpus_training_service is None:
        _corpus_training_service = CorpusTrainingService()
    return _corpus_training_service
