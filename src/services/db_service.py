from sqlalchemy import create_engine, event, text
from sqlalchemy.pool import QueuePool
from pymysql import OperationalError as MySQLOperationalError
from loguru import logger

from config.settings import get_settings

QUERY_TIMEOUT_MS = 5000  # 5 seconds


class QueryTimeout(Exception):
    """Raised when a query exceeds the execution time limit."""
    pass


class DatabaseService:
    """MySQL database service for executing SQL queries."""

    def __init__(self):
        settings = get_settings()
        self.engine = create_engine(
            settings.db_url,
            poolclass=QueuePool,
            pool_size=5,
            max_overflow=10,
            pool_recycle=3600,
            echo=False,
        )
        # Set max execution time on every new connection
        @event.listens_for(self.engine, "connect")
        def _set_max_exec_time(dbapi_conn, connection_record):
            cursor = dbapi_conn.cursor()
            cursor.execute(f"SET SESSION MAX_EXECUTION_TIME = {QUERY_TIMEOUT_MS}")
            cursor.close()

        logger.info(f"Connected to MySQL: {settings.mysql_host}:{settings.mysql_port}/{settings.mysql_database}")

    def execute_query(self, sql: str) -> tuple[list[str], list[list]]:
        """Execute SQL and return (headers, rows).

        Raises QueryTimeout if query exceeds MAX_EXECUTION_TIME.
        """
        try:
            with self.engine.connect() as conn:
                result = conn.execute(text(sql))
                headers = list(result.keys()) if result.returns_rows else []
                rows = [list(row) for row in result.fetchall()] if result.returns_rows else []
                return headers, rows
        except MySQLOperationalError as e:
            # MySQL error code 3024 = query execution time exceeded
            if e.args and e.args[0] == 3024:
                raise QueryTimeout(f"Query exceeded {QUERY_TIMEOUT_MS}ms timeout")
            raise
        except Exception as e:
            raise

    def test_connection(self) -> bool:
        try:
            with self.engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return True
        except Exception as e:
            logger.error(f"Database connection test failed: {e}")
            return False
