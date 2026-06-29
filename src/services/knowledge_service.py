import threading
from urllib.parse import unquote

import pymysql
import requests
from dbutils.pooled_db import PooledDB
from loguru import logger

from config.settings import get_settings


class QueryTimeoutError(Exception):
    pass


class KnowledgeService:
    """Knowledge retrieval: MixedSearch API + local MySQL operations."""

    def __init__(self):
        settings = get_settings()
        self.base_url = settings.robert_ner_service_url.rstrip("/")
        self.timeout = 30
        pwd = unquote(settings.mysql_password)

        # Fast pool for SQL validation (8s thread timeout, 5s network read timeout)
        self._pool = PooledDB(
            creator=pymysql,
            maxconnections=10,
            mincached=2,
            maxcached=5,
            maxusage=None,
            setsession=[],
            ping=1,
            blocking=True,
            host=settings.mysql_host,
            port=settings.mysql_port,
            user=settings.mysql_user,
            password=pwd,
            database=settings.mysql_database,
            charset="utf8mb4",
            autocommit=True,
            connect_timeout=10,
            read_timeout=5,
        )

        # Long-running pool for data fetch (600s network read timeout)
        self._pool_long = PooledDB(
            creator=pymysql,
            maxconnections=0,
            mincached=2,
            maxcached=5,
            maxshared=3,
            blocking=True,
            maxusage=None,
            setsession=[],
            ping=0,
            host=settings.mysql_host,
            port=settings.mysql_port,
            user=settings.mysql_user,
            password=pwd,
            database=settings.mysql_database,
            charset="utf8",
            read_timeout=600,
        )

    def search_knowledge(
        self,
        query: str,
        original_query: str = "",
        extract_entity: str = "",
        business_type: int = 1,
        rank_number: int = 3,
        upper_threshold: float = 0.5,
        top_n: int = 50,
    ) -> dict:
        """Call MixedSearch API to retrieve DDL, docs, SQL pairs, etc.

        Returns dict with keys: ddls, docs, sql_pairs, ddl_relations, header_info, fixed_sql_info
        """
        url = f"{self.base_url}/powerOutageService/MixedSearch"
        payload = {
            "query": query,
            "original_query": original_query or query,
            "extract_entity": extract_entity or "",
            "rank_number": rank_number,
            "upper_threshold": upper_threshold,
            "top_n": top_n,
            "business_type": business_type,
        }

        try:
            resp = requests.post(url, json=payload, timeout=self.timeout)
            resp.raise_for_status()
            json_body = resp.json()
        except Exception as e:
            logger.error(f"[KnowledgeService] MixedSearch request failed: {e}")
            return {
                "ddls": [],
                "docs": [],
                "sql_pairs": [],
                "ddl_relations": "",
                "header_info": [],
                "fixed_sql_info": [],
            }

        search_data = json_body.get("search_data", {})
        docs = []
        ddls = []
        sql_pairs = []
        ddl_relations = ""
        header_info = []
        fixed_sql_info = []

        if search_data:
            for item in search_data.get("document", []):
                docs.append(item.get("content", ""))

            for item in search_data.get("ddl", []):
                ddls.append(item.get("content", ""))

            for item in search_data.get("qa", []):
                sql_pairs.append(item.get("content", {}))

            ddl_relations = search_data.get("ddl_relations", "")
            header_info = search_data.get("header_info", [])
            fixed_sql_info = search_data.get("fixed_sql_info", [])

        # logger.info(
        #     f"[KnowledgeService] MixedSearch returned: "
        #     f"{len(ddls)} ddls, {len(docs)} docs, {len(sql_pairs)} sql_pairs"
        # )

        logger.info(
            f"[KnowledgeService] MixedSearch returned: "
            f"{len(sql_pairs)} sql_pairs"
        )

        return {
            "ddls": ddls,
            "docs": docs,
            "sql_pairs": sql_pairs,
            "ddl_relations": ddl_relations,
            "header_info": header_info,
            "fixed_sql_info": fixed_sql_info,
        }

    def validate_sql(self, sql: str) -> tuple[bool, str]:
        """SQL查数: validate SQL with 8s thread timeout.

        Returns (is_valid, error_msg).
        """
        clean_sql = sql.replace("\\n", " ").replace("\n", " ")
        thread_res: dict = {"result": None, "error": None}
        conn = None

        try:
            conn = self._pool.connection()

            def _run_query():
                try:
                    cursor = conn.cursor()
                    cursor.execute(clean_sql)
                    thread_res["result"] = cursor.fetchall()
                    cursor.close()
                except Exception as e:
                    thread_res["error"] = e

            thread = threading.Thread(target=_run_query, daemon=True)
            thread.start()
            thread.join(timeout=8)

            if thread.is_alive():
                logger.warning(f"[KnowledgeService] SQL validation timeout (8s)")
                try:
                    conn.close()
                except Exception:
                    pass
                return False, "SQL验证超时（8秒）"

            if thread_res["error"]:
                raise thread_res["error"]

            logger.info("[KnowledgeService] SQL validation passed")
            return True, ""

        except (pymysql.err.ProgrammingError, pymysql.err.OperationalError) as e:
            msg = str(e)
            logger.info(f"[KnowledgeService] SQL validation failed: {msg}")
            return False, msg

        except Exception as e:
            logger.error(f"[KnowledgeService] SQL validation error: {e}")
            return False, str(e)

        finally:
            if conn:
                try:
                    conn.close()
                except Exception:
                    pass

    def fetch_data(self, sql: str) -> tuple[bool, list[str], list, str]:
        """SQL获数: execute SQL and fetch actual data (600s read timeout).

        Returns (is_valid, table_headers, rows, error_msg).
        """
        clean_sql = sql.replace("\\n", " ").replace("\n", " ")
        conn = None

        try:
            conn = self._pool_long.connection()
            cursor = conn.cursor()
            cursor.execute(clean_sql)

            # Get column names from cursor.description
            headers = [desc[0] for desc in cursor.description] if cursor.description else []
            rows = cursor.fetchall()
            cursor.close()

            # Convert tuples to list of tuples for consistency
            result = [list(row) for row in rows] if rows else []
            logger.info(f"[KnowledgeService] SQL fetch data: {len(result)} rows, headers={headers}")
            return True, headers, result, ""

        except (pymysql.err.ProgrammingError, pymysql.err.OperationalError) as e:
            msg = str(e)
            logger.info(f"[KnowledgeService] SQL fetch data failed: {msg}")
            return False, [], [], msg

        except Exception as e:
            logger.error(f"[KnowledgeService] SQL fetch data error: {e}")
            return False, [], [], str(e)

        finally:
            if conn:
                try:
                    conn.close()
                except Exception:
                    pass

    @staticmethod
    def _extract_table_headers(sql: str) -> list[str]:
        """Extract column aliases from SELECT ... AS `alias` patterns."""
        import re

        def clean_comments(s):
            s = re.sub(r'--[^\n]*', '', s)
            s = re.sub(r'/\*.*?\*/', '', s, flags=re.DOTALL)
            return s

        sql = clean_comments(sql)
        select_match = re.search(r'SELECT\b', sql, re.IGNORECASE)
        if not select_match:
            return []

        start = select_match.end()
        depth = 0
        i = start
        keywords = ['FROM', 'WHERE', 'GROUP', 'ORDER', 'LIMIT', 'HAVING', 'UNION']

        while i < len(sql):
            ch = sql[i]
            if ch == '(':
                depth += 1
            elif ch == ')':
                depth -= 1
            elif ch in ("'", '"', '`'):
                quote = ch
                i += 1
                while i < len(sql) and sql[i] != quote:
                    i += 1
                i += 1
                continue
            if depth == 0:
                for kw in keywords:
                    if re.match(rf'\b{kw}\b', sql[i:], re.IGNORECASE):
                        select_body = sql[start:i]
                        fields = []
                        cur = ""
                        d = 0
                        for c in select_body:
                            if c == '(':
                                d += 1
                                cur += c
                            elif c == ')':
                                d -= 1
                                cur += c
                            elif c == ',' and d == 0:
                                fields.append(cur.strip())
                                cur = ""
                            else:
                                cur += c
                        if cur.strip():
                            fields.append(cur.strip())

                        headers = []
                        for f in fields:
                            m = re.search(r'AS\s+`?([^`,\s)]+)`?\s*$', f, re.IGNORECASE)
                            if m:
                                headers.append(m.group(1).strip('`'))
                            else:
                                m2 = re.match(r'\s*(\w+)', f)
                                headers.append(m2.group(1) if m2 else f)
                        return headers
            i += 1
        return []
