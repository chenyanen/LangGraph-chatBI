import asyncio
import os
import sys
from loguru import logger

# Add neo4j-graphrag/src to Python path
_graphrag_src = os.path.join(os.path.dirname(__file__), '..', 'neo4j-graphrag', 'src')
if _graphrag_src not in sys.path:
    sys.path.insert(0, os.path.abspath(_graphrag_src))

import neo4j
from neo4j_graphrag.experimental.components.entity_subgraph_retriever import EntitySubgraphRetriever
from neo4j_graphrag.experimental.components.semantic_table_retriever import SemanticTableRetriever
from neo4j_graphrag.experimental.components.reranker import ResultReranker
from neo4j_graphrag.experimental.components.ddl_generator import build_sql_context
from neo4j_graphrag.experimental.components.types import QueryEntities, RetrieverResultModel

from config.settings import get_settings
from src.models.schemas import NEREntity
from src.services.entity_extraction_service import EntityExtractionService
from src.services.metric_service import get_metric_service
from src.services.embedding_service import EmbeddingServiceAdapter

# Embeddings cache path (pre-computed column/table embeddings)
_CACHE_PATH = os.path.join(os.path.dirname(__file__), '..', 'neo4j-graphrag', 'examples', 'data', 'embeddings_cache.json')

# Types to hide from NER results (same as NERQueryExtractor)
_HIDDEN_ENTITY_TYPES = frozenset({"start_time", "end_time", "start_date", "end_date"})
# Types to ignore (same as NERQueryExtractor)
_IGNORED_ENTITY_TYPES = frozenset({"bureau_code", "bureau_code_length"})


def _entities_to_query_entities(entities: list[NEREntity], query_text: str) -> QueryEntities:
    """Convert EntityExtractionService output to QueryEntities for graph retrieval.

    Applies the same filtering/transformation as NERQueryExtractor._parse_entities:
    - Filter out hidden time types and ignored types
    - Rename "admin" to "admin_name"
    - Deduplicate by word
    """
    result_entities: list[str] = []
    entity_types: dict[str, str] = {}
    confidences: dict[str, float] = {}
    seen: set[str] = set()

    for e in entities:
        etype = e.type
        if etype in _HIDDEN_ENTITY_TYPES or etype in _IGNORED_ENTITY_TYPES:
            continue
        if etype == "admin":
            etype = "admin_name"
        word = e.word
        if not word or word in seen:
            continue
        seen.add(word)
        result_entities.append(word)
        entity_types[word] = etype
        confidences[word] = e.confidence if e.confidence is not None else 1.0

    return QueryEntities(
        entities=result_entities,
        entity_types=entity_types,
        query_text=query_text,
        confidences=confidences,
    )


class GraphRetrievalService:
    """Neo4j graph-based knowledge retrieval: NER + Dense dual-path pipeline."""

    def __init__(self):
        settings = get_settings()
        self.driver = neo4j.GraphDatabase.driver(
            settings.neo4j_uri,
            auth=(settings.neo4j_user, settings.neo4j_password),
            warn_notification_severity=None,
        )
        self.mode = settings.graph_retrieval_mode
        self.top_k = settings.graph_top_k
        self.reranker_top_k = settings.graph_reranker_top_k
        self.metric_enabled = settings.metric_retrieval_enabled
        self.database = "neo4j"

        # Pre-create reusable components for dense path
        self._embedder = EmbeddingServiceAdapter()
        self._dense_retriever = SemanticTableRetriever(
            driver=self.driver,
            embedder=self._embedder,
            top_k=self.top_k,
            cache_path=_CACHE_PATH,
            neo4j_database=self.database,
        )

        logger.info(
            f"[GraphRetrieval] Initialized: mode={self.mode}, "
            f"top_k={self.top_k}, reranker_top_k={self.reranker_top_k}"
        )

    async def retrieve(self, query_text: str, entities: list | None = None) -> str:
        """Execute NER + Dense dual-path retrieval, return structured SQL context.

        Returns the output of build_sql_context(): DDL + table descriptions + JOIN paths.

        Args:
            query_text: The user query text.
            entities: Optional list of NER entities (dicts with 'type' key) from entity extraction.
                      Used to inject lookup tables when specific entity types are detected.
        """
        logger.info(f"[GraphRetrieval] Retrieving for: {query_text}")

        # ── NER path ──
        async def ner_path() -> RetrieverResultModel:
            entity_svc = EntityExtractionService()
            ner_entities = await entity_svc.extract_entities(query_text, entity_source="final_entity")
            entities = _entities_to_query_entities(ner_entities, query_text)
            if not entities.entities:
                logger.info("[GraphRetrieval] NER: no entities found")
                return RetrieverResultModel(items=[], source="ner")
            entity_types = list(set(entities.entity_types.values()))
            logger.info(f"[GraphRetrieval] NER entities: {entities.entities}, types: {entity_types}")
            retriever = EntitySubgraphRetriever(driver=self.driver, top_k=self.top_k + 2, neo4j_database=self.database)
            result = await retriever.run(entities)
            # names = [item.metadata.get("table_name", "") for item in result.items]
            # logger.info(f"[GraphRetrieval] NER matched tables: {names}")
            return result

        # ── Dense path ──
        async def dense_path() -> RetrieverResultModel:
            result = await self._dense_retriever.run(query_text)
            return result

        # ── Run paths based on mode ──
        if self.mode == "both":
            ner_result, dense_result = await asyncio.gather(ner_path(), dense_path())
        elif self.mode == "ner":
            ner_result = await ner_path()
            dense_result = RetrieverResultModel(items=[], source="dense")
        else:  # dense
            ner_result = RetrieverResultModel(items=[], source="ner")
            dense_result = await dense_path()

        # ── Rerank ──
        if not ner_result.items and not dense_result.items:
            logger.info("[GraphRetrieval] No tables found from either path")
            return ""

        reranker = ResultReranker(
            source_weights={"ner": 0.4, "dense": 0.6},
            top_k=self.reranker_top_k,
        )
        merged = await reranker.run(ner_result, dense_result, query_text=query_text)

        merged_names = []
        tmp = []
        for item in merged.items:
            name = item.metadata.get("table_name")
            score = item.metadata.get("rerank_score", 0)
            hits = item.metadata.get("hit_count", 1)
            merged_names.append(name)
            tmp.append([name, f"{score:.3f}", hits])
        logger.info(f"[GraphRetrieval]  query: {query_text} ， 检索结果：{tmp}")

        # ── Inject lookup tables based on entity types ──
        _LOOKUP_TABLE_INJECTIONS = {
            "admin_name": "icing_admin_code_mapping",
        }
        if entities:
            entity_types = set()
            for e in entities:
                if isinstance(e, dict):
                    entity_types.add(e.get("type", ""))
                elif hasattr(e, "type"):
                    entity_types.add(e.type)
            for etype, table in _LOOKUP_TABLE_INJECTIONS.items():
                if etype in entity_types and table not in merged_names:
                    merged_names.append(table)
                    logger.info(f"[GraphRetrieval] Injected lookup table: {table} (entity: {etype})")

        # ── Build structured context ──
        context = build_sql_context(merged_names, self.driver, neo4j_database=self.database)
        logger.info(f"[GraphRetrieval] Context built: {len(context)} chars, {len(merged_names)} tables")

        # ── Metric retrieval ──
        if self.metric_enabled:
            try:
                metric_svc = get_metric_service()
                matched_metrics = await metric_svc.retrieve(query_text, top_k=3)
                if matched_metrics:
                    metrics_context = "\n".join(m.to_context() for m in matched_metrics)
                    context += "\n\n## 相关指标定义\n" + metrics_context
                    logger.info(f"[GraphRetrieval] Added {len(matched_metrics)} metrics to context")
                else:
                    logger.info("[GraphRetrieval] No matching metrics found")
            except Exception as e:
                logger.warning(f"[GraphRetrieval] Metric retrieval failed: {e}")
        else:
            logger.info("[GraphRetrieval] Metric retrieval disabled")

        return context

    def invalidate_cache(self):
        """Clear in-memory embeddings cache so next query rebuilds from disk."""
        self._dense_retriever._cache = None
        logger.info("[GraphRetrieval] In-memory cache invalidated")

    def close(self):
        self._embedder.close()
        self.driver.close()
        logger.info("[GraphRetrieval] Driver closed")
