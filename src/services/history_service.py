import json
import sqlite3
from datetime import datetime
from pathlib import Path
from loguru import logger


DB_PATH = Path(__file__).parent.parent.parent / "data" / "history.db"


class HistoryService:
    """Stores and retrieves query history using a local SQLite database."""

    def __init__(self):
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _get_conn(self):
        conn = sqlite3.connect(str(DB_PATH))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        with self._get_conn() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS query_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT,
                    query TEXT NOT NULL,
                    rewritten_query TEXT,
                    generated_sql TEXT,
                    query_results TEXT,
                    table_headers TEXT,
                    show_details TEXT,
                    summary TEXT,
                    error TEXT,
                    status TEXT DEFAULT 'success',
                    duration INTEGER DEFAULT 0,
                    created_at TEXT DEFAULT (datetime('now', 'localtime'))
                )
            """)
            conn.commit()
        logger.info(f"History DB initialized at {DB_PATH}")

    def save(self, data: dict) -> int:
        with self._get_conn() as conn:
            cursor = conn.execute(
                """INSERT INTO query_history
                   (session_id, query, rewritten_query, generated_sql,
                    query_results, table_headers, show_details, summary,
                    error, status, duration)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    data.get("session_id", ""),
                    data.get("query", ""),
                    data.get("rewritten_query", ""),
                    data.get("generated_sql", ""),
                    json.dumps(data.get("query_results", []), ensure_ascii=False),
                    json.dumps(data.get("table_headers", []), ensure_ascii=False),
                    json.dumps(data.get("show_details", []), ensure_ascii=False),
                    data.get("summary", ""),
                    data.get("error", ""),
                    "success" if not data.get("error") else "error",
                    data.get("duration", 0),
                ),
            )
            conn.commit()
            return cursor.lastrowid

    def list(self, page: int = 1, page_size: int = 20, query: str | None = None) -> dict:
        offset = (page - 1) * page_size
        where_clause = ""
        params: list = []
        if query:
            where_clause = "WHERE query LIKE ?"
            params.append(f"%{query}%")

        with self._get_conn() as conn:
            total = conn.execute(
                f"SELECT COUNT(*) FROM query_history {where_clause}", params
            ).fetchone()[0]

            rows = conn.execute(
                f"""SELECT * FROM query_history {where_clause}
                    ORDER BY created_at DESC LIMIT ? OFFSET ?""",
                params + [page_size, offset],
            ).fetchall()

        items = []
        for row in rows:
            item = dict(row)
            item["query_results"] = json.loads(item.get("query_results") or "[]")
            item["table_headers"] = json.loads(item.get("table_headers") or "[]")
            item["show_details"] = json.loads(item.get("show_details") or "[]")
            items.append(item)

        return {"items": items, "total": total, "page": page, "page_size": page_size}

    def get(self, record_id: int) -> dict | None:
        with self._get_conn() as conn:
            row = conn.execute(
                "SELECT * FROM query_history WHERE id = ?", (record_id,)
            ).fetchone()
        if not row:
            return None
        item = dict(row)
        item["query_results"] = json.loads(item.get("query_results") or "[]")
        item["table_headers"] = json.loads(item.get("table_headers") or "[]")
        item["show_details"] = json.loads(item.get("show_details") or "[]")
        return item
