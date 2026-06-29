import asyncio
import re
from datetime import datetime
from loguru import logger

from src.models.schemas import QueryState, SubQueryResultItem, BusinessType
from src.services.graph_retrieval_service import GraphRetrievalService
from src.services.knowledge_service import KnowledgeService
from src.services.llm_service import get_llm_node
from src.services.entity_extraction_service import EntityExtractionService
from src.services.sql_match_service import get_sql_match_service
from src.services.sql_postprocess import fix_sql_syntax
from config.settings import get_settings

_ks: KnowledgeService | None = None
_gs: GraphRetrievalService | None = None


def get_ks() -> KnowledgeService:
    global _ks
    if _ks is None:
        _ks = KnowledgeService()
    return _ks


def get_gs() -> GraphRetrievalService:
    global _gs
    if _gs is None:
        _gs = GraphRetrievalService()
    return _gs


def _try_template_match(sub_query: str, entities: list, template_query: str) -> tuple[str | None, list[dict]]:
    """Try to assemble SQL from template matching.

    Returns:
        (assembled_sql, matched_pairs): 如果完全匹配返回 SQL，否则返回 (None, 匹配到的模板对列表供 few-shot 使用)
    """
    try:
        match_svc = get_sql_match_service()
        matches = match_svc.match(template_query or sub_query, top_k=3, threshold=0.7)
        mch = [{"question": m["question"], "score": m["score"], "keyword_score": m["keyword_score"],
                "vector_score": m["vector_score"]} for m in matches] if matches else []
        logger.info(f"[SubQueryProcessor] Template matched: {mch}")
        if not matches:
            return None, []

        entity_map: dict[str, str] = {}
        for e in entities:
            if isinstance(e, dict):
                entity_map[e.get("type", "")] = e.get("word", "")
            else:
                entity_map[e.type] = e.word

        # 尝试完全组装第一个匹配
        for match in matches:
            sql_template = match.get("template_sql", "")
            if not sql_template:
                continue

            assembled = sql_template
            unresolved = set()
            for placeholder in re.findall(r'\{(\w+)\}', assembled):
                if placeholder in entity_map:
                    assembled = assembled.replace(f'{{{placeholder}}}', entity_map[placeholder])
                else:
                    unresolved.add(placeholder)

            if not unresolved:
                logger.info(f"[SubQueryProcessor] Template matched: {assembled[:200]}...")
                return assembled, matches

        # 没有完全匹配，返回匹配到的模板对作为 few-shot 示例
        logger.info(f"[SubQueryProcessor] No full template match, {len(matches)} candidates for few-shot")
        return None, matches

    except Exception as e:
        logger.debug(f"[SubQueryProcessor] Template match failed: {e}")
        return None, []


def _format_sql_pairs(pairs: list) -> str:
    """格式化 sql_pairs 为清晰的 few-shot 示例文本。"""
    if not pairs:
        return "（无匹配的 SQL 示例）"
    lines = []
    for i, p in enumerate(pairs, 1):
        q = p.get("question", p.get("natural_language", ""))
        s = p.get("sql", p.get("template_sql", ""))
        if q and s:
            lines.append(f"示例{i}：{q}\nSQL：{s}")
    return "\n\n".join(lines) if lines else "（无匹配的 SQL 示例）"


def _build_entity_str(entities: list) -> str:
    """将实体列表格式化为字符串。"""
    if not entities:
        return ""
    parts = []
    for e in entities:
        if isinstance(e, dict):
            parts.append(f"{e.get('type', '')}={e.get('word', '')}")
        else:
            parts.append(f"{e.type}={e.word}")
    return ", ".join(parts)


# ─── Path A: Local template matching + Neo4j graph context ────────────────


def _generate_sql_local(sub_query: str, state: QueryState) -> tuple[str, str, str]:
    """本地模板匹配 + Neo4j 图谱检索 → LLM 生成 SQL。

    Returns: (generated_sql, formatted_pairs, graph_context)
    """
    assembled_sql, matched_pairs = _try_template_match(sub_query, state.entities, state.template_query)
    if assembled_sql:
        return fix_sql_syntax(assembled_sql), "", ""

    # 模板未完全匹配，用匹配到的模板作为 few-shot + Neo4j 图谱上下文
    sql_pairs = []
    if matched_pairs:
        sql_pairs = [{"question": p["question"], "sql": p["template_sql"], "source": "local_template"}
                     for p in matched_pairs]

    graph_context = ""
    gs = get_gs()
    try:
        graph_context = asyncio.run(gs.retrieve(sub_query, entities=state.entities))
    except Exception as e:
        logger.error(f"[SubQueryProcessor] Graph retrieval failed: {e}")

    formatted_pairs = _format_sql_pairs(sql_pairs)

    chain = get_llm_node(
        prompt_file="sql_generation.txt",
        user_template_file="sql_user_template.txt",
        response_model=None,
        temperature=0.1,
    )

    try:
        result = chain.invoke({
            "current_date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "query": sub_query,
            "entity": str(state.entities),
            "create_query": state.template_query,
            "sql_pairs": formatted_pairs,
            "graph_context": graph_context,
            "error_feedback": "",
        })
        generated_sql = fix_sql_syntax(result.get("sql", ""))
        logger.info(f"[SubQueryProcessor] LLM generated SQL (local):\n {generated_sql}")
        return generated_sql, formatted_pairs, graph_context
    except Exception as e:
        logger.error(f"[SubQueryProcessor] SQL generation error (local): {e}")
        return "", formatted_pairs, graph_context


# ─── Path B: External MixedSearch API ─────────────────────────────────────


def _generate_sql_external(sub_query: str, state: QueryState) -> tuple[str, str, str]:
    """外部 MixedSearch API 检索知识 → LLM 生成 SQL。

    Returns: (generated_sql, formatted_pairs, graph_context)
    """
    ks = get_ks()
    extract_entity = _build_entity_str(state.entities)

    _bt_map = {
        BusinessType.MONITORING: 1,
        BusinessType.PREDICTION: 2,
        BusinessType.DEICING: 3,
        BusinessType.MANUAL: 4,
    }
    business_type = _bt_map.get(state.business_type, 1) if state.business_type else 1

    knowledge = ks.search_knowledge(
        query=sub_query,
        original_query=state.query,
        extract_entity=extract_entity,
        business_type=business_type,
    )
    sql_pairs = knowledge.get("sql_pairs", [])

    # 格式化 sql_pairs
    formatted_pairs = _format_sql_pairs(sql_pairs)

    # Graph retrieval: NER + Dense dual-path → reranker → build_sql_context
    graph_context = ""
    gs = get_gs()
    try:
        graph_context = asyncio.run(gs.retrieve(sub_query, entities=state.entities))
    except Exception as e:
        logger.error(f"[SubQueryProcessor] Graph retrieval failed: {e}")

    chain = get_llm_node(
        prompt_file="sql_generation.txt",
        user_template_file="sql_user_template.txt",
        response_model=None,
        temperature=0.1,
    )

    try:
        result = chain.invoke({
            "current_date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "query": sub_query,
            "entity": str(state.entities),
            "create_query": state.template_query,
            "sql_pairs": formatted_pairs,
            "graph_context": graph_context,
            "error_feedback": "",
        })
        generated_sql = fix_sql_syntax(result.get("sql", ""))
        logger.info(f"[SubQueryProcessor] LLM generated SQL (external):\n {generated_sql}")
        return generated_sql, formatted_pairs, graph_context
    except Exception as e:
        logger.error(f"[SubQueryProcessor] SQL generation error (external): {e}")
        return "", formatted_pairs, graph_context


# ─── Main entry ───────────────────────────────────────────────────────────


def process_sub_query(state) -> dict:
    """Process a single sub-query: generate SQL → validate → fetch data."""
    # Send API passes dict, convert to QueryState
    if isinstance(state, dict):
        state = QueryState(**state)
    idx = state.sub_query_idx
    sub_query = state.sub_queries[idx] if idx < len(state.sub_queries) else state.rewritten_query
    logger.info(f"[SubQueryProcessor] Processing sub-query [{idx}]: {sub_query}")

    settings = get_settings()
    mode = settings.sql_generation_mode
    logger.info(f"[SubQueryProcessor] SQL generation mode: {mode}")

    # 根据配置选择路径
    if mode == "local":
        generated_sql, formatted_pairs, graph_context = _generate_sql_local(sub_query, state)
    else:
        generated_sql, formatted_pairs, graph_context = _generate_sql_external(sub_query, state)

    # Step 3: SQL查数 (validate) → SQL获数 (fetch data), with retry on failure
    # Skip execution in sql_only mode
    if state.pipeline_mode == "sql_only":
        return {
            "sub_query_results": [SubQueryResultItem(
                sub_query=sub_query,
                generated_sql=generated_sql,
                query_results=[],
                table_headers=[],
                error="" if generated_sql else "SQL generation failed",
            )]
        }

    MAX_RETRY = 3
    ks = get_ks()
    query_results = []
    table_headers = []
    error = ""

    if not generated_sql:
        error = "SQL generation failed"
    else:
        knowledge_ctx = {
            "sql_pairs": formatted_pairs,
            "graph_context": graph_context,
        }
        chain = get_llm_node(
            prompt_file="sql_generation.txt",
            user_template_file="sql_user_template.txt",
            response_model=None,
            temperature=0.1,
        )
        for attempt in range(MAX_RETRY):
            # Step 3a: SQL查数 — validate SQL
            is_valid, msg = ks.validate_sql(generated_sql)
            if not is_valid:
                error = msg
                logger.warning(f"[SubQueryProcessor] SQL查数 failed (attempt {attempt + 1}/{MAX_RETRY}): {msg}")
                if attempt + 1 >= MAX_RETRY:
                    logger.error(f"[SubQueryProcessor] Max retries reached")
                    break
                # SQL重试: reuse same chain with error feedback
                try:
                    retry_result = chain.invoke({
                        "current_date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        "query": sub_query,
                        "entity": str(state.entities),
                        "create_query": state.template_query,
                        "error_feedback": f"\n# 上一轮报错SQL\n{generated_sql}\n\n# 上一轮报错信息\n{msg}",
                        **knowledge_ctx,
                    })
                    generated_sql = fix_sql_syntax(retry_result.get("sql", ""))
                    logger.info(f"[SubQueryProcessor] Retry SQL: {generated_sql}...")
                except Exception as retry_e:
                    logger.error(f"[SubQueryProcessor] Retry LLM error: {retry_e}")
                    break
            else:
                # Step 3b: SQL获数 — fetch actual data
                logger.info(f"[SubQueryProcessor] SQL查数 passed, fetching data...")
                fetch_ok, headers, rows, fetch_msg = ks.fetch_data(generated_sql)
                if fetch_ok:
                    table_headers = headers
                    query_results = [dict(zip(headers, row)) for row in rows] if rows and headers else []
                    logger.info(f"[SubQueryProcessor] Got {len(query_results)} rows")
                    error = ""
                else:
                    # SQL查数 passed but SQL获数 failed — still treat as valid SQL
                    logger.warning(f"[SubQueryProcessor] SQL获数 failed: {fetch_msg}")
                    table_headers = []
                    query_results = []
                    error = ""
                break

    # Return single result item (operator.add reducer appends it)
    return {
        "sub_query_results": [SubQueryResultItem(
            sub_query=sub_query,
            generated_sql=generated_sql,
            query_results=query_results,
            table_headers=table_headers,
            error=error,
        )]
    }
