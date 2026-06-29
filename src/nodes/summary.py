import json

from datetime import datetime
from loguru import logger

from src.models.schemas import QueryState, SummaryResult
from src.services.llm_service import get_llm_node


def summary_node(state: QueryState) -> dict:
    """Generate summary and chart configuration from sub-query results."""
    sub_results = state.sub_query_results
    logger.info(f"[Summary] Generating summary for {len(sub_results)} sub-query results")

    # Build result data from sub_query_results
    result_data = []
    for r in sub_results:
        result_data.append({
            "sub_query": r.sub_query,
            "sql": r.generated_sql,
            "table_header": r.table_headers,
            "rows": r.query_results,
        })

    # Fallback: if no sub_query_results, use legacy fields
    if not result_data:
        result_data.append({
            "sub_query": state.rewritten_query,
            "sql": state.generated_sql,
            "table_header": state.table_headers,
            "rows": state.query_results,
        })

    chain = get_llm_node(
        prompt_file="summary_chart.txt",
        user_template_file="summary_user.txt",
        response_model=SummaryResult,
        temperature=0.3,
    )

    try:
        result = chain.invoke({
            "current_date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "query": state.query,
            "result": str(result_data),
        })
        logger.info(f"[Summary] Summary: {result.get('summary', '')}...")

        show_details = result.get("sub_query_show_detail", [])
        # LLM may return sub_query_show_detail as a JSON string rather than parsed objects
        if isinstance(show_details, str):
            try:
                show_details = json.loads(show_details)
            except json.JSONDecodeError:
                logger.warning("[Summary] Failed to parse sub_query_show_detail as JSON")
                show_details = []

        return {
            "summary": result.get("summary", ""),
            "show_details": show_details,
        }
    except Exception as e:
        logger.error(f"[Summary] Error: {e}")
        # Fallback: show first sub-query result as table
        first = sub_results[0] if sub_results else None
        rows = first.query_results if first else state.query_results
        headers = first.table_headers if first else state.table_headers
        return {
            "summary": "数据查询完成，请查看表格数据。",
            "show_details": [{
                "show_type": "1",
                "show_data": {
                    "title": "查询结果",
                    "data": [[str(v) for v in row.values()] for row in rows[:50]],
                    "table_header": headers,
                },
            }],
        }
