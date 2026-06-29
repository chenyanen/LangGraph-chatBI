from loguru import logger

from src.models.schemas import QueryState
from src.services.knowledge_service import KnowledgeService


_knowledge_service: KnowledgeService | None = None


def get_knowledge_service() -> KnowledgeService:
    global _knowledge_service
    if _knowledge_service is None:
        _knowledge_service = KnowledgeService()
    return _knowledge_service


async def knowledge_retrieval_node(state: QueryState) -> dict:
    """Retrieve relevant knowledge (SQL pairs, DDL, documents) for the query."""
    logger.info(f"[KnowledgeRetrieval] Query: {state.rewritten_query}")

    ks = get_knowledge_service()

    # Retrieve SQL pairs
    sql_pairs = ks.search_sql_pairs(state.rewritten_query, limit=3)

    # Retrieve all DDLs (in production, filter by relevance)
    ddls = ks.get_ddl()

    # Retrieve all documents
    docs = ks.get_docs()

    # Get DDL relations
    ddl_relations = ks.get_ddl_relations()

    # Get header info and fixed SQL info
    header_info = ks.get_header_info()
    fixed_sql_info = ks.get_fixed_sql_info()

    logger.info(f"[KnowledgeRetrieval] Retrieved {len(sql_pairs)} SQL pairs, {len(ddls)} DDLs, {len(docs)} docs")

    return {
        "sql_pairs": sql_pairs,
        "ddls": ddls,
        "docs": docs,
        "ddl_relations": ddl_relations,
        "header_info": header_info,
        "fixed_sql_info": fixed_sql_info,
    }
