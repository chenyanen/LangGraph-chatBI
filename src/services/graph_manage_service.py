"""知识图谱管理服务：DDL导入、LLM文档提取、Neo4j同步。"""

import asyncio
import json
import os
import re
import sys
from pathlib import Path

from loguru import logger

from src.services.task_progress import get_progress

# Add neo4j-graphrag paths to Python path
_graphrag_root = os.path.join(os.path.dirname(__file__), '..', 'neo4j-graphrag')
_graphrag_src = os.path.join(_graphrag_root, 'src')
if _graphrag_src not in sys.path:
    sys.path.insert(0, os.path.abspath(_graphrag_src))
if os.path.abspath(_graphrag_root) not in sys.path:
    sys.path.insert(0, os.path.abspath(_graphrag_root))

from config.settings import get_settings

PROJECT_ROOT = Path(__file__).parent.parent.parent


def split_comment(comment: str, max_len: int = 50, min_len: int = 10) -> list[str]:
    """将长 comment 拆分为多个短 comment 数组。

    按句号/分号先拆分，再按逗号拆分过长段落，合并过短片段。
    """
    if not comment:
        return [""]

    raw_segs = re.split(r'[。；;]+', comment)
    segments = []
    for seg in raw_segs:
        seg = seg.strip()
        if not seg:
            continue
        if len(seg) <= max_len:
            segments.append(seg)
        else:
            sub_segs = re.split(r'[，,、]+', seg)
            for sub in sub_segs:
                sub = sub.strip()
                if sub:
                    segments.append(sub[:max_len] if len(sub) > max_len else sub)

    if not segments:
        return [comment[:max_len] if len(comment) > max_len else comment]

    merged = []
    for seg in segments:
        if merged and len(merged[-1]) < min_len:
            merged[-1] = merged[-1] + seg
        elif merged and len(seg) < min_len:
            merged[-1] = merged[-1] + seg
        else:
            merged.append(seg)

    result = []
    for seg in merged:
        if len(seg) > max_len:
            result.append(seg[:max_len])
        else:
            result.append(seg)

    return result if result else [""]
DDL_DIR = PROJECT_ROOT / "data" / "ddl"
DOC_DIR = PROJECT_ROOT / "data" / "doc"
CACHE_PATH = PROJECT_ROOT / "src" / "neo4j-graphrag" / "examples" / "data" / "embeddings_cache.json"


class GraphManageService:
    """知识图谱管理：DDL解析 + LLM文档提取 + Neo4j写入。"""

    def __init__(self):
        settings = get_settings()
        self.neo4j_uri = settings.neo4j_uri
        self.neo4j_user = settings.neo4j_user
        self.neo4j_password = settings.neo4j_password
        self.neo4j_database = "neo4j"

    async def sync_to_neo4j_async(self) -> str:
        """异步同步到 Neo4j，返回任务 ID 供前端轮询。"""
        progress = get_progress()
        task_id = progress.create("sync_neo4j", [
            "清空 Neo4j 数据",
            "解析 DDL 文件",
            "LLM 提取文档描述",
            "合并描述信息",
            "写入 Neo4j",
            "清除缓存",
        ])

        asyncio.create_task(self._run_sync_task(task_id))
        return task_id

    async def _run_sync_task(self, task_id: str):
        """后台执行同步任务。"""
        progress = get_progress()
        result = {
            "ddl_tables": 0,
            "doc_tables": 0,
            "nodes_written": 0,
            "rels_written": 0,
            "neo4j_cleared": False,
            "cache_cleared": False,
            "errors": [],
        }

        try:
            # Step 0: 清空 Neo4j 数据（create 时已设置 step_message，直接执行）
            import neo4j
            driver = neo4j.GraphDatabase.driver(
                self.neo4j_uri,
                auth=(self.neo4j_user, self.neo4j_password),
                warn_notification_severity=None,
            )
            with driver.session(database=self.neo4j_database) as session:
                session.run("MATCH (n) DETACH DELETE n")
            driver.close()
            result["neo4j_cleared"] = True

            # Step 1: 解析 DDL 文件
            progress.next_step(task_id)
            tables = self._parse_ddl_files()
            result["ddl_tables"] = len(tables)
            progress.update_step_message(task_id, f"已解析 {len(tables)} 个表")

            if not tables:
                result["errors"].append("未找到 DDL 文件或解析结果为空")
                progress.fail(task_id, "未找到 DDL 文件或解析结果为空")
                return

            # Step 2: LLM 提取文档描述（最耗时，内部按文件更新进度）
            progress.next_step(task_id)
            doc_results = await self._extract_docs_via_llm(task_id)
            result["doc_tables"] = len(doc_results)
            progress.update_step_message(task_id, f"已提取 {len(doc_results)} 个表的描述")

            # Step 3: 合并描述信息 + SQL 模板对补充
            progress.next_step(task_id)
            self._merge_descriptions(tables, doc_results)
            self._enrich_from_sql_pairs(tables)

            # Step 4: 写入 Neo4j
            progress.next_step(task_id)
            from examples.build_graph.ddl_to_kg import build_graph, write_to_neo4j
            graph = build_graph(tables)
            result["nodes_written"] = len(graph.nodes)
            result["rels_written"] = len(graph.relationships)
            progress.update_step_message(task_id, f"正在写入 {len(graph.nodes)} 个节点、{len(graph.relationships)} 条关系...")
            await write_to_neo4j(graph, self.neo4j_uri, (self.neo4j_user, self.neo4j_password), self.neo4j_database)

            # Step 5: 清除缓存
            progress.next_step(task_id)
            if CACHE_PATH.exists():
                CACHE_PATH.unlink()
                result["cache_cleared"] = True
            try:
                from src.nodes.sub_query_processor import _gs
                if _gs is not None:
                    _gs.invalidate_cache()
            except Exception as e:
                logger.warning(f"[GraphSync] Could not invalidate in-memory cache: {e}")
            # 清除 SQL 模板对匹配缓存
            try:
                from src.services.sql_match_service import get_sql_match_service
                get_sql_match_service().invalidate_cache()
            except Exception as e:
                logger.warning(f"[GraphSync] Could not invalidate SQL match cache: {e}")

            progress.finish(task_id, result=result,
                          message=f"DDL {result['ddl_tables']} 表, "
                                  f"文档 {result['doc_tables']} 表, "
                                  f"写入 {result['nodes_written']} 节点、{result['rels_written']} 关系")

        except Exception as e:
            logger.error(f"[GraphSync] Async task failed: {e}")
            progress.fail(task_id, str(e))

    async def sync_to_neo4j(self) -> dict:
        """完整同步流程：清空Neo4j → DDL解析 → LLM文档提取 → Neo4j写入 → 缓存清除。"""
        result = {
            "ddl_tables": 0,
            "doc_tables": 0,
            "nodes_written": 0,
            "rels_written": 0,
            "neo4j_cleared": False,
            "cache_cleared": False,
            "errors": [],
        }

        # Step 0: Clear all Neo4j data (全量替换)
        logger.info("[GraphSync] Step 0: Clearing all Neo4j data...")
        try:
            import neo4j
            driver = neo4j.GraphDatabase.driver(
                self.neo4j_uri,
                auth=(self.neo4j_user, self.neo4j_password),
                warn_notification_severity=None,
            )
            with driver.session(database=self.neo4j_database) as session:
                session.run("MATCH (n) DETACH DELETE n")
            driver.close()
            result["neo4j_cleared"] = True
            logger.info("[GraphSync] Neo4j data cleared")
        except Exception as e:
            logger.error(f"[GraphSync] Failed to clear Neo4j: {e}")
            result["errors"].append(f"清空 Neo4j 失败: {e}")
            return result

        # Step 1: Parse DDL files
        logger.info("[GraphSync] Step 1: Parsing DDL files...")
        tables = self._parse_ddl_files()
        result["ddl_tables"] = len(tables)
        logger.info(f"[GraphSync] Parsed {len(tables)} tables from DDL files")

        if not tables:
            result["errors"].append("未找到 DDL 文件或解析结果为空")
            return result

        # Step 2: LLM extract from doc files
        logger.info("[GraphSync] Step 2: Extracting from doc files via LLM...")
        doc_results = await self._extract_docs_via_llm()
        result["doc_tables"] = len(doc_results)
        logger.info(f"[GraphSync] Extracted descriptions for {len(doc_results)} tables")

        # Step 3: Merge DDL structure with LLM-extracted descriptions + SQL pair enrichment
        logger.info("[GraphSync] Step 3: Merging DDL + doc descriptions...")
        self._merge_descriptions(tables, doc_results)
        self._enrich_from_sql_pairs(tables)

        # Step 4: Build graph and write to Neo4j
        logger.info("[GraphSync] Step 4: Writing to Neo4j...")
        from examples.build_graph.ddl_to_kg import build_graph, write_to_neo4j
        graph = build_graph(tables)
        result["nodes_written"] = len(graph.nodes)
        result["rels_written"] = len(graph.relationships)
        logger.info(f"[GraphSync] Graph: {len(graph.nodes)} nodes, {len(graph.relationships)} relationships")

        await write_to_neo4j(graph, self.neo4j_uri, (self.neo4j_user, self.neo4j_password), self.neo4j_database)
        logger.info("[GraphSync] Neo4j write complete")

        # Step 5: Clear embeddings cache (file + in-memory)
        logger.info("[GraphSync] Step 5: Clearing embeddings cache...")
        if CACHE_PATH.exists():
            CACHE_PATH.unlink()
            result["cache_cleared"] = True
            logger.info("[GraphSync] Disk cache cleared")
        # Clear in-memory cache in GraphRetrievalService singleton
        try:
            from src.nodes.sub_query_processor import _gs
            if _gs is not None:
                _gs.invalidate_cache()
                logger.info("[GraphSync] In-memory cache invalidated")
        except Exception as e:
            logger.warning(f"[GraphSync] Could not invalidate in-memory cache: {e}")
        # Clear SQL match service cache
        try:
            from src.services.sql_match_service import get_sql_match_service
            get_sql_match_service().invalidate_cache()
            logger.info("[GraphSync] SQL match cache invalidated")
        except Exception as e:
            logger.warning(f"[GraphSync] Could not invalidate SQL match cache: {e}")

        logger.info("[GraphSync] Sync complete!")
        return result

    def _parse_ddl_files(self) -> dict:
        """读取 data/ddl/ 下所有文件并解析。"""
        from examples.build_graph.ddl_to_kg import parse_ddl_text
        if not DDL_DIR.exists():
            return {}
        all_tables = {}
        for f in sorted(DDL_DIR.iterdir()):
            if f.is_file() and f.suffix.lower() in (".txt", ".sql"):
                content = f.read_text(encoding="utf-8")
                tables = parse_ddl_text(content)
                all_tables.update(tables)
                logger.info(f"  Parsed {f.name}: {len(tables)} tables")
        return all_tables

    async def _extract_docs_via_llm(self, task_id: str | None = None) -> dict:
        """用 LLM 从业务文档中提取表描述和字段描述。"""
        if not DOC_DIR.exists():
            return {}

        from src.services.llm_service import get_llm
        llm = get_llm(temperature=0.1)

        doc_files = [f for f in sorted(DOC_DIR.iterdir())
                     if f.is_file() and f.suffix.lower() in (".txt", ".docx")]

        all_results = {}
        progress = get_progress() if task_id else None
        total = len(doc_files)

        for i, f in enumerate(doc_files):
            if f.suffix.lower() == ".txt":
                content = f.read_text(encoding="utf-8")
            elif f.suffix.lower() == ".docx":
                try:
                    from docx import Document
                    doc = Document(str(f))
                    content = "\n".join(p.text for p in doc.paragraphs)
                except ImportError:
                    logger.warning(f"  python-docx 未安装，跳过 {f.name}")
                    continue
            else:
                continue

            table_name = f.stem
            if progress:
                progress.update_step_message(task_id, f"正在处理 {f.name} ({i + 1}/{total})")
            logger.info(f"  Extracting from {f.name}...")
            try:
                result = await self._extract_single_doc(llm, table_name, content)
                if result:
                    all_results[table_name] = result
            except Exception as e:
                logger.error(f"  Failed to extract from {f.name}: {e}")

        return all_results

    async def _extract_single_doc(self, llm, table_name: str, content: str) -> dict | None:
        """用 LLM 从单个文档中提取表描述和字段描述。"""
        prompt = f"""你是一个数据库文档分析专家。请从以下业务文档中提取该表的描述信息。

## 要求
1. 提取表的中文描述（表定位/核心作用）
2. 提取每个字段的中文描述
3. 严格按照 JSON 格式输出

## 输出格式
```json
{{
  "table_name": "{table_name}",
  "table_comment": "表的中文描述，概括表的用途和数据范围",
  "columns": {{
    "字段名1": "字段的中文描述",
    "字段名2": "字段的中文描述"
  }}
}}
```

## 文档内容
{content[:8000]}
"""
        from langchain_core.messages import HumanMessage
        response = await llm.ainvoke([HumanMessage(content=prompt)])
        text = response.content if hasattr(response, "content") else str(response)

        # Extract JSON from response
        import re
        m = re.search(r'```json\s*(.*?)\s*```', text, re.DOTALL)
        if m:
            return json.loads(m.group(1))
        m = re.search(r'(\{.*\})', text, re.DOTALL)
        if m:
            return json.loads(m.group(1))
        logger.warning(f"  Failed to parse LLM response for {table_name}")
        return None

    def _merge_descriptions(self, tables: dict, doc_results: dict):
        """将 LLM 提取的描述合并到 DDL 解析的表结构中。"""
        for table_name, doc in doc_results.items():
            if table_name not in tables:
                logger.warning(f"  Doc '{table_name}' has no matching DDL table, skipping")
                continue

            table = tables[table_name]
            # Merge table comment (split into list for Neo4j array storage)
            if doc.get("table_comment"):
                comment = doc["table_comment"]
                if isinstance(comment, list):
                    comment = ", ".join(str(c) for c in comment)
                table.comment = split_comment(str(comment))

            # Merge column comments (ensure string)
            col_comments = doc.get("columns", {})
            for col in table.columns:
                if col.name in col_comments and col_comments[col.name]:
                    cmt = col_comments[col.name]
                    if isinstance(cmt, list):
                        cmt = ", ".join(str(c) for c in cmt)
                    col.comment = str(cmt)

            logger.info(f"  Merged {table_name}: table_comment={'yes' if table.comment else 'no'}, "
                        f"column_comments={sum(1 for c in table.columns if c.comment)}")

    def _enrich_from_sql_pairs(self, tables: dict):
        """用 SQL 模板对的 question 补充 Column/Table 的 comment 描述。"""
        from src.services.sql_pair_service import get_sql_pair_service
        import jieba

        svc = get_sql_pair_service()
        pairs = svc.load_all()
        if not pairs:
            return

        # 收集每个表/字段关联的业务关键词
        table_keywords: dict[str, set] = {}   # table_name -> set of keywords
        column_keywords: dict[str, set] = {}  # "table.column" -> set of keywords

        for pair in pairs:
            sql = pair.get("template_sql", "")
            question = pair.get("question", "")
            if not sql or not question:
                continue

            # 从 SQL 中提取表名
            tables_in_sql = set()
            for m in re.finditer(r'(?:FROM|JOIN)\s+(\w+)', sql, re.IGNORECASE):
                tables_in_sql.add(m.group(1).lower())

            # 从 SQL 中提取字段名
            columns_in_sql = set()
            for m in re.finditer(r'(?:WHERE|AND|ON|OR)\s+(\w+)\s*[=<>!]', sql, re.IGNORECASE):
                columns_in_sql.add(m.group(1).lower())
            for m in re.finditer(r'(?:ORDER|GROUP)\s+BY\s+(\w+)', sql, re.IGNORECASE):
                columns_in_sql.add(m.group(1).lower())

            # 用 jieba 对 question 分词，提取业务关键词
            words = {w.strip() for w in jieba.cut(question) if len(w.strip()) > 1}

            # 关联到表
            for tbl in tables_in_sql:
                if tbl not in table_keywords:
                    table_keywords[tbl] = set()
                table_keywords[tbl].update(words)

            # 关联到字段
            for col_name in columns_in_sql:
                for tbl in tables_in_sql:
                    key = f"{tbl}.{col_name}"
                    if key not in column_keywords:
                        column_keywords[key] = set()
                    column_keywords[key].update(words)

        # 将关键词追加到 Table.comment
        enriched_tables = 0
        for table_name, table in tables.items():
            tbl_lower = table_name.lower()
            if tbl_lower in table_keywords:
                existing = set()
                if table.comment:
                    if isinstance(table.comment, list):
                        existing = set(table.comment)
                    else:
                        existing = {table.comment}
                new_keywords = table_keywords[tbl_lower] - existing
                if new_keywords:
                    merged = list(existing) + sorted(new_keywords)
                    table.comment = merged
                    enriched_tables += 1

        # 将关键词追加到 Column.comment
        enriched_columns = 0
        for table_name, table in tables.items():
            tbl_lower = table_name.lower()
            for col in table.columns:
                key = f"{tbl_lower}.{col.name.lower()}"
                if key in column_keywords:
                    existing = col.comment or ""
                    new_keywords = column_keywords[key] - {existing}
                    if new_keywords:
                        col.comment = (existing + "；" + "；".join(sorted(new_keywords))) if existing else "；".join(sorted(new_keywords))
                        enriched_columns += 1

        logger.info(f"[GraphSync] Enriched from SQL pairs: {enriched_tables} tables, {enriched_columns} columns")
