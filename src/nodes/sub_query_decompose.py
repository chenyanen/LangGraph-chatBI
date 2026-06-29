from loguru import logger

from src.models.schemas import QueryState, SubQueryResult
from src.services.llm_service import get_llm_node


def sub_query_decompose_node(state: QueryState) -> dict:
    """Decompose the original query into sub-queries if needed."""
    logger.info(f"[SubQueryDecompose] Input: {state.rewritten_query}")

    chain = get_llm_node(
        prompt_file="sub_query_decompose.txt",
        user_template_file="sub_query_user.txt",
        response_model=SubQueryResult,
        temperature=0.1,
    )

    try:
        result = chain.invoke({
            "query": state.rewritten_query,
        })
        sub_queries = result.get("sub_query", [state.rewritten_query])
        if isinstance(sub_queries, str):
            sub_queries = [sub_queries]
        reasons = result.get("reasons", "")

        logger.info(f"[SubQueryDecompose] Sub-queries: {sub_queries}")
        return {
            "sub_queries": sub_queries,
            "decomposition_reason": reasons,
        }
    except Exception as e:
        logger.error(f"[SubQueryDecompose] Error: {e}")
        return {
            "sub_queries": [state.rewritten_query],
            "decomposition_reason": str(e),
        }
