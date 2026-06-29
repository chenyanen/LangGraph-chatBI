from loguru import logger

from src.models.schemas import QueryState
from src.services.db_service import DatabaseService

_db_service: DatabaseService | None = None


def get_db_service() -> DatabaseService:
    global _db_service
    if _db_service is None:
        _db_service = DatabaseService()
    return _db_service


def sql_execution_node(state: QueryState) -> dict:
    """Execute the generated SQL and return results."""
    sql = state.generated_sql
    logger.info(f"[SQLExecution] Executing: {sql[:200]}...")

    if not sql:
        return {
            "error": "No SQL to execute",
            "query_results": [],
            "table_headers": [],
        }

    try:
        db = get_db_service()
        headers, rows = db.execute_query(sql)
        results = [dict(zip(headers, row)) for row in rows]
        logger.info(f"[SQLExecution] Got {len(results)} rows")
        return {
            "query_results": results,
            "table_headers": headers,
            "error": "",
            "error_sql": "",
            "error_msg": "",
        }
    except Exception as e:
        logger.error(f"[SQLExecution] Error: {e}")
        return {
            "query_results": [],
            "table_headers": [],
            "error_sql": sql,
            "error_msg": str(e),
            "error": str(e),
        }
