from datetime import datetime
from loguru import logger

from src.models.schemas import QueryState, SQLGenerationResult
from src.services.llm_service import get_llm_node


def sql_generation_node(state: QueryState) -> dict:
    """Generate SQL from the user query and retrieved knowledge."""
    logger.info(f"[SQLGeneration] Query: {state.rewritten_query}")

    chain = get_llm_node(
        prompt_file="sql_generation.txt",
        user_template_file="sql_user_template.txt",
        response_model=SQLGenerationResult,
        temperature=0.1,
    )

    try:
        result = chain.invoke({
            "current_date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "query": state.rewritten_query,
            "entity": str(state.entities),
            "create_query": state.template_query,
            "sql_pairs": str(state.sql_pairs),
            "ddls": str(state.ddls),
            "docs": str(state.docs),
            "ddl_relations": state.ddl_relations,
            "header_info": str(state.header_info),
            "fixed_sql_info": str(state.fixed_sql_info),
        })
        logger.info(f"[SQLGeneration] Generated SQL: {result.get('sql', '')[:200]}...")
        return {
            "generated_sql": result.get("sql", ""),
            "sql_confidence": result.get("confidence", 0.0),
            "retry_count": 2,
        }
    except Exception as e:
        logger.error(f"[SQLGeneration] Error: {e}")
        return {
            "generated_sql": "",
            "sql_confidence": 0.0,
            "error": str(e),
        }
