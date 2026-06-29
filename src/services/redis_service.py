import json
from loguru import logger

import redis

from config.settings import get_settings

MAX_HISTORY_TURNS = 5


class RedisService:
    """Redis-based session history storage for multi-turn conversation."""

    def __init__(self):
        settings = get_settings()
        self.client = redis.Redis(
            host=settings.redis_host,
            port=settings.redis_port,
            db=settings.redis_db,
            decode_responses=True,
        )
        self.ttl = 3600 * 24  # 24 hours

    def get_history(self, session_id: str) -> list[dict]:
        """Retrieve conversation history for a session."""
        if not session_id:
            return []
        try:
            key = f"iqs:history:{session_id}"
            data = self.client.lrange(key, 0, -1)
            history = [json.loads(item) for item in data]
            logger.info(f"[Redis] Loaded {len(history)} history turns for session {session_id}")
            return history
        except Exception as e:
            logger.error(f"[Redis] Failed to get history: {e}")
            return []

    def save_history(self, session_id: str, query: str, summary: str, rewritten_query: str = ""):
        """Save a conversation turn (query + summary + rewritten_query) to history."""
        if not session_id:
            return
        try:
            key = f"iqs:history:{session_id}"
            turn = json.dumps({
                "query": query,
                "summary": summary,
                "rewritten_query": rewritten_query or query,
            }, ensure_ascii=False)
            self.client.rpush(key, turn)
            self.client.ltrim(key, -(MAX_HISTORY_TURNS * 2), -1)
            self.client.expire(key, self.ttl)
            logger.info(f"[Redis] Saved history turn for session {session_id}")
        except Exception as e:
            logger.error(f"[Redis] Failed to save history: {e}")

    def clear_history(self, session_id: str):
        """Clear conversation history for a session."""
        if not session_id:
            return
        try:
            key = f"iqs:history:{session_id}"
            self.client.delete(key)
            logger.info(f"[Redis] Cleared history for session {session_id}")
        except Exception as e:
            logger.error(f"[Redis] Failed to clear history: {e}")
