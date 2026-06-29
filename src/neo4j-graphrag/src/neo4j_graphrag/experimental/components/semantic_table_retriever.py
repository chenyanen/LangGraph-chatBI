from __future__ import annotations

import json
import re
from loguru import logger
from pathlib import Path
from typing import Optional

import neo4j
import numpy as np

from neo4j_graphrag.embeddings.base import Embedder
from neo4j_graphrag.experimental.components.types import RetrieverResultModel
from neo4j_graphrag.experimental.pipeline.component import Component
from neo4j_graphrag.types import RetrieverResultItem



class SemanticTableRetriever(Component):
    """Retrieves table DDLs from Neo4j by semantic similarity.

    Computes cosine similarity between the user query and Column comment fields.
    Filters columns where similarity >= threshold, counts matches per table,
    and uses match count to differentiate table scores.

    Args:
        driver: Neo4j driver instance.
        embedder: Embedder instance for computing embeddings.
        top_k: Maximum number of tables to return.
        similarity_threshold: Minimum cosine similarity to count as a match.
        neo4j_database: Neo4j database name.
    """

    def __init__(
        self,
        driver: neo4j.Driver,
        embedder: Embedder,
        top_k: int = 10,
        similarity_threshold: float = 0.5,
        neo4j_database: Optional[str] = None,
        cache_path: Optional[str] = None,
    ) -> None:
        self.driver = driver
        self.embedder = embedder
        self.top_k = top_k
        self.similarity_threshold = similarity_threshold
        self.neo4j_database = neo4j_database
        self.cache_path = Path(cache_path) if cache_path else None
        self._cache: Optional[dict] = None

    def _load_or_build_cache(self) -> dict:
        """Load embeddings from cache file, or build from Neo4j + embedder."""
        if self._cache is not None:
            return self._cache

        # Try loading from cache file
        if self.cache_path and self.cache_path.exists():
            logger.info(f"  [Dense] Loading embeddings cache from {self.cache_path}")
            with open(self.cache_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            # Backward compatibility: convert old single-vector format to list format
            if data["table_embeddings"] and not isinstance(data["table_embeddings"][0][0], list):
                data["table_embeddings"] = [[v] for v in data["table_embeddings"]]
            if data["table_comments"] and isinstance(data["table_comments"], dict):
                data["table_comments"] = {k: [v] if isinstance(v, str) else v for k, v in data["table_comments"].items()}
            self._cache = data
            logger.info(f"  [Dense] Cache loaded: {len(data['columns'])} columns, {len(data['table_names'])} tables")
            return self._cache

        # Build cache from Neo4j + embedder
        logger.info("  [Dense] Building embeddings cache from Neo4j...")
        columns = self._get_all_columns()
        if not columns:
            raise ValueError("No columns found in Neo4j")

        # Collect unique table descriptions (may be string or list from Neo4j)
        table_comments_raw: dict[str, str | list[str]] = {}
        for c in columns:
            if c["table_name"] not in table_comments_raw:
                table_comments_raw[c["table_name"]] = c["table_comment"] or ""

        table_names_ordered = list(table_comments_raw.keys())

        # Normalize: split long comments into segments, keep as list
        table_comments: dict[str, list[str]] = {}
        for name in table_names_ordered:
            raw = table_comments_raw[name]
            if isinstance(raw, list):
                table_comments[name] = [self._truncate_desc(s) for s in raw]
            else:
                table_comments[name] = self._split_comment(raw)

        # Embed all column comments
        col_comments = [c["col_comment"] or "" for c in columns]
        logger.info(f"  [Dense] Embedding {len(col_comments)} column comments...")
        col_vecs = self.embedder.embed_batch(col_comments)

        # Embed table descriptions (one vector per comment segment)
        all_table_descs = []
        table_vec_indices = []  # (start, end) for each table
        for name in table_names_ordered:
            descs = table_comments[name]
            start = len(all_table_descs)
            all_table_descs.extend(descs)
            table_vec_indices.append((start, start + len(descs)))

        logger.info(f"  [Dense] Embedding {len(all_table_descs)} table description segments...")
        all_table_vecs = self.embedder.embed_batch(all_table_descs)

        # Group vectors by table
        table_vecs = []
        for start, end in table_vec_indices:
            table_vecs.append(all_table_vecs[start:end])

        data = {
            "columns": columns,
            "col_embeddings": col_vecs,
            "table_names": table_names_ordered,
            "table_comments": table_comments,
            "table_embeddings": table_vecs,
        }

        # Save to cache file
        if self.cache_path:
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.cache_path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            logger.info(f"  [Dense] Cache saved to {self.cache_path}")

        self._cache = data
        return self._cache

    async def run(self, query_text: str) -> RetrieverResultModel:
        """Embed query, find semantically similar columns and tables, return DDLs."""
        # Step 1: Load or build cache (columns + embeddings)
        try:
            cache = self._load_or_build_cache()
        except Exception as e:
            logger.error(f"  [Dense] Failed to load/build cache: {e}")
            return RetrieverResultModel(items=[], source="dense")

        columns = cache["columns"]
        col_vecs = np.array(cache["col_embeddings"])
        table_names_ordered = cache["table_names"]
        table_comments = cache["table_comments"]
        table_vecs_list = cache["table_embeddings"]  # list of list-of-vectors

        # Step 2: Embed query
        query_vec = np.array(self.embedder.embed_query(query_text))

        # Step 3: Compute cosine similarity for columns
        col_similarities = self._cosine_similarity(query_vec, col_vecs)

        # Step 3b: Keyword matching bonus
        # Extract meaningful keywords from query (Chinese 2-4 char grams)
        query_keywords = self._extract_keywords(query_text)
        if query_keywords:
            for i, col in enumerate(columns):
                col_text = col["col_name"] + (col["col_comment"] or "")
                if any(kw in col_text for kw in query_keywords):
                    col_similarities[i] = min(col_similarities[i] + 0.1, 1.0)

        # Step 4: Compute cosine similarity for table descriptions
        # Each table may have multiple comment vectors; take the max similarity
        table_sim_map: dict[str, float] = {}
        for i, name in enumerate(table_names_ordered):
            vecs = np.array(table_vecs_list[i])
            sims = self._cosine_similarity(query_vec, vecs)
            table_sim_map[name] = float(np.max(sims))

        # Step 4b: Keyword bonus for table descriptions
        if query_keywords:
            for name in table_names_ordered:
                desc_text = "".join(table_comments.get(name, []))
                if any(kw in desc_text for kw in query_keywords):
                    table_sim_map[name] = min(table_sim_map[name] + 0.15, 1.0)

        # Step 5: Filter columns where similarity >= threshold
        table_matches: dict[str, list[dict]] = {}
        for col, sim in zip(columns, col_similarities):
            if sim >= self.similarity_threshold:
                table_name = col["table_name"]
                table_matches.setdefault(table_name, []).append({
                    "col_name": col["col_name"],
                    "similarity": float(sim),
                    "table_comment": col["table_comment"],
                })

        # Step 5b: Also include tables whose description similarity >= threshold
        for name, sim in table_sim_map.items():
            if sim >= self.similarity_threshold and name not in table_matches:
                table_matches[name] = []
                # logger.info(f"    [Dense] 表描述匹配: {name} (sim={sim:.3f})")

        # Debug: log top similarity scores
        top_col_sims = sorted(
            zip([c["table_name"] + "." + c["col_name"] for c in columns], col_similarities),
            key=lambda x: x[1], reverse=True,
        )[:10]
        # logger.info("  [Dense] Top 10 列相似度:")
        # for name, sim in top_col_sims:
        #     logger.info(f"    {name}: {sim:.3f}")

        top_table_sims = sorted(
            table_sim_map.items(), key=lambda x: x[1], reverse=True,
        )[:6]
        # logger.info("  [Dense] Top 6 表描述相似度:")
        # for name, sim in top_table_sims:
        #     logger.info(f"    {name}: {sim:.3f}")

        if not table_matches:
            logger.info(f"  [Dense] No columns/tables with similarity >= {self.similarity_threshold}")
            return RetrieverResultModel(items=[], source="dense")

        # Step 6: Compute per-table average similarity across ALL columns
        table_col_count: dict[str, int] = {}
        table_sim_sum: dict[str, float] = {}
        for col, sim in zip(columns, col_similarities):
            tname = col["table_name"]
            table_col_count[tname] = table_col_count.get(tname, 0) + 1
            table_sim_sum[tname] = table_sim_sum.get(tname, 0) + sim

        table_avg_sim: dict[str, float] = {}
        for tname in table_col_count:
            table_avg_sim[tname] = table_sim_sum[tname] / table_col_count[tname]

        # logger.info(f"  [Dense] Found {len(table_matches)} tables with matching columns:")
        # for table_name, matches in table_matches.items():
        #     total = table_col_count.get(table_name, 1)
        #     avg = table_avg_sim.get(table_name, 0)
            # logger.info(f"    - {table_name}: {len(matches)}/{total} matching columns (avg_sim={avg:.4f})")

        # Step 7: Generate DDL for each matched table, sorted by avg similarity
        items: list[RetrieverResultItem] = []
        sorted_tables = sorted(
            table_matches.items(),
            key=lambda x: table_avg_sim.get(x[0], 0),
            reverse=True,
        )

        for table_name, matches in sorted_tables[: self.top_k]:
            ddl = self._generate_ddl(table_name)
            match_count = len(matches)
            total_cols = table_col_count.get(table_name, 1)
            col_score = table_avg_sim.get(table_name, 0)
            table_sim = table_sim_map.get(table_name, 0)
            score = col_score * 0.6 + table_sim * 0.4

            table_comment = table_comments.get(table_name, [""])[0]
            if matches:
                table_comment = matches[0].get("table_comment", table_comment)
            items.append(
                RetrieverResultItem(
                    content=ddl,
                    metadata={
                        "score": score,
                        "source": "dense",
                        "table_name": table_name,
                        "table_comment": table_comment,
                        "match_count": match_count,
                        "table_desc_sim": float(table_sim),
                        "matched_columns": [
                            {"col": m["col_name"], "sim": m["similarity"]}
                            for m in matches
                        ],
                    },
                )
            )

        return RetrieverResultModel(items=items, source="dense")

    @staticmethod
    def _extract_keywords(text: str) -> set[str]:
        """Extract meaningful Chinese keywords from query text.

        Uses sliding window of 2-4 characters for Chinese text,
        and splits by spaces/punctuation for mixed text.
        """
        import re
        keywords: set[str] = set()
        # Extract Chinese character sequences
        chinese_parts = re.findall(r'[一-鿿]+', text)
        for part in chinese_parts:
            # 2-4 char sliding window
            for n in (4, 3, 2):
                for i in range(len(part) - n + 1):
                    keywords.add(part[i:i + n])
        # Also extract meaningful tokens from mixed text
        for token in re.split(r'[\s,，。、;；:：!！?？]+', text):
            token = token.strip()
            if len(token) >= 2:
                keywords.add(token)
        return keywords

    @staticmethod
    def _split_comment(comment: str, max_len: int = 50, min_len: int = 10) -> list[str]:
        """Split a long table comment into multiple focused segments.

        Splits on sentence boundaries (。；) first, then by commas if needed.
        Merges very short segments (< min_len) with adjacent ones.
        """
        if not comment:
            return [""]

        # First split by sentence-ending punctuation
        raw_segs = re.split(r'[。；;]+', comment)
        segments = []
        for seg in raw_segs:
            seg = seg.strip()
            if not seg:
                continue
            if len(seg) <= max_len:
                segments.append(seg)
            else:
                # Further split by commas
                sub_segs = re.split(r'[，,、]+', seg)
                for sub in sub_segs:
                    sub = sub.strip()
                    if sub:
                        segments.append(sub[:max_len] if len(sub) > max_len else sub)

        if not segments:
            return [comment[:max_len] if len(comment) > max_len else comment]

        # Merge very short segments with adjacent ones
        merged = []
        for seg in segments:
            if merged and len(merged[-1]) < min_len:
                merged[-1] = merged[-1] + seg
            elif merged and len(seg) < min_len:
                merged[-1] = merged[-1] + seg
            else:
                merged.append(seg)

        # Final cleanup: trim any that are still over max_len
        result = []
        for seg in merged:
            if len(seg) > max_len:
                result.append(seg[:max_len])
            else:
                result.append(seg)

        return result if result else [""]

    def _get_all_columns(self) -> list[dict]:
        """Fetch all columns with their table info from Neo4j."""
        query = """
        MATCH (t:Table)-[:HAS_COLUMN]->(c:Column)
        RETURN t.name AS table_name, t.comment AS table_comment,
               c.name AS col_name, c.comment AS col_comment
        ORDER BY t.name, c.name
        """
        with self.driver.session(database=self.neo4j_database) as session:
            result = session.run(query)
            return [dict(r) for r in result]

    @staticmethod
    def _truncate_desc(desc: str, max_len: int = 50) -> str:
        """Truncate table description to first sentence for better embedding quality."""
        if not desc:
            return ""
        # Cut at first Chinese period, comma after key info, or max_len
        for sep in ["。", "，", ","]:
            idx = desc.find(sep)
            if 0 < idx < max_len:
                return desc[:idx]
        if len(desc) > max_len:
            return desc[:max_len]
        return desc

    @staticmethod
    def _cosine_similarity(query_vec: np.ndarray, col_vecs: np.ndarray) -> np.ndarray:
        """Compute cosine similarity between query and each column vector."""
        query_norm = np.linalg.norm(query_vec)
        if query_norm == 0:
            return np.zeros(len(col_vecs))

        col_norms = np.linalg.norm(col_vecs, axis=1)
        # Avoid division by zero
        col_norms = np.where(col_norms == 0, 1.0, col_norms)

        return (col_vecs @ query_vec) / (col_norms * query_norm)

    def _generate_ddl(self, table_name: str) -> str:
        """Generate CREATE TABLE DDL for a given table."""
        with self.driver.session(database=self.neo4j_database) as session:
            col_result = session.run(
                """
                MATCH (t:Table {name: $name})-[:HAS_COLUMN]->(c:Column)
                RETURN c.name AS col_name, c.data_type AS data_type,
                       c.is_nullable AS nullable, c.comment AS comment
                ORDER BY c.ordinal_position
                """,
                name=table_name,
            )
            cols = list(col_result)

            con_result = session.run(
                """
                MATCH (t:Table {name: $name})-[:HAS_CONSTRAINT]->(con:Constraint)
                RETURN con.type AS con_type, con.columns AS con_cols
                """,
                name=table_name,
            )
            constraints = list(con_result)

        lines: list[str] = []
        for c in cols:
            nullable = "NULL" if c["nullable"] else "NOT NULL"
            comment = f" -- {c['comment']}" if c["comment"] else ""
            lines.append(f"    {c['col_name']} {c['data_type']} {nullable}{comment}")

        for con in constraints:
            if con["con_type"] == "PRIMARY_KEY":
                pk_cols = (
                    con["con_cols"]
                    if isinstance(con["con_cols"], list)
                    else [con["con_cols"]]
                )
                lines.append(f"    PRIMARY KEY ({', '.join(pk_cols)})")

        return f"CREATE TABLE {table_name} (\n" + ",\n".join(lines) + "\n);"
