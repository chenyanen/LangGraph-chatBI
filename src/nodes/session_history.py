from loguru import logger

from src.models.schemas import QueryState
from src.services.redis_service import RedisService

_redis_service: RedisService | None = None


def get_redis_service() -> RedisService:
    global _redis_service
    if _redis_service is None:
        _redis_service = RedisService()
    return _redis_service


def load_session_history(state: QueryState) -> dict:
    """Load conversation history from Redis before query rewrite."""
    logger.info(f"[SessionHistory] Loading history for session: {state.session_id}")
    try:
        rs = get_redis_service()
        history = rs.get_history(state.session_id)
        return {"conversation_history": history}
    except Exception as e:
        logger.warning(f"[SessionHistory] Failed to load history: {e}")
        return {"conversation_history": []}


def save_session_history(state: QueryState) -> dict:
    """Save current conversation turn to Redis after summary."""
    logger.info(f"[SessionHistory] Saving history for session: {state.session_id}")
    try:
        rs = get_redis_service()
        rs.save_history(state.session_id, state.query, state.summary, state.rewritten_query)
    except Exception as e:
        logger.warning(f"[SessionHistory] Failed to save history: {e}")
    return {}
