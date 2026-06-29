#  Copyright (c) "Neo4j"
#  Neo4j Sweden AB [https://neo4j.com]
#  #
#  Licensed under the Apache License, Version 2.0 (the "License");
#  you may not use this file except in compliance with the License.
#  You may obtain a copy of the License at
#  #
#      https://www.apache.org/licenses/LICENSE-2.0
#  #
#  Unless required by applicable law or agreed to in writing, software
#  distributed under the License is distributed on an "AS IS" BASIS,
#  WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
#  See the License for the specific language governing permissions and
#  limitations under the License.
from __future__ import annotations

import re
from loguru import logger
from typing import Any, Optional

from neo4j_graphrag.experimental.components.types import RetrieverResultModel
from neo4j_graphrag.experimental.pipeline.component import Component


# Query intent patterns → table boost rules
# When a query matches an intent pattern, tables in the boost list get a score bonus.
INTENT_TABLE_BOOSTS: list[dict[str, Any]] = [
    {
        "patterns": [r"预测未来", r"预测.{0,6}小时", r"未来\d+小时", r"未来\d+天"],
        "boost_tables": ["tc_fb_yj_main_tower_h"],
        "reason": "prediction_intent",
    },
    {
        "patterns": [r"人工填报", r"根据人工"],
        "boost_tables": ["ods_fb_iceinfo"],
        "reason": "manual_observation_intent",
    },
]


class ResultReranker(Component):
    """Merges and re-ranks results from multiple retrieval sources.

    Args:
        source_weights: Per-source weights, e.g. {"ner": 0.4, "keyword": 0.3}.
            If None, equal weights are used.
        top_k: Final number of items to keep.
        deduplication: Whether to deduplicate by content.
    """

    def __init__(
        self,
        source_weights: Optional[dict[str, float]] = None,
        top_k: int = 10,
        deduplication: bool = True,
    ) -> None:
        self.source_weights = source_weights
        self.top_k = top_k
        self.deduplication = deduplication

    async def run(self, *args: RetrieverResultModel, query_text: str = "", **kwargs: RetrieverResultModel) -> RetrieverResultModel:
        """Merge results from multiple sources, re-rank by score and hit count.

        Accepts RetrieverResultModel as positional args or keyword args.
        Each RetrieverResultModel must carry its source string in the `source` field.

        Scoring: per-source min-max normalization → source weight → hit count boost.
        Tables matched by multiple sources get higher scores.
        """
        # Combine positional and keyword results
        all_input: list[RetrieverResultModel] = list(args) + [
            v for v in kwargs.values() if isinstance(v, RetrieverResultModel)
        ]

        # Collect all items with their source
        all_items: list[tuple[dict[str, Any], str]] = []

        for result in all_input:
            source = result.source or "unknown"
            for item in result.items:
                meta = item.metadata or {}
                all_items.append(
                    ({"item": item, "score": meta.get("score", 0.5)}, source)
                )

        if not all_items:
            return RetrieverResultModel(items=[], source="merged")

        # Count how many distinct sources each table appears in
        table_sources: dict[str, set[str]] = {}
        for entry, source in all_items:
            table_name = (entry["item"].metadata or {}).get("table_name", "")
            if table_name:
                table_sources.setdefault(table_name, set()).add(source)

        # Determine weights
        sources_seen = {src for _, src in all_items}
        if self.source_weights:
            weights = self.source_weights
        else:
            equal = 1.0 / len(sources_seen) if sources_seen else 0.5
            weights = {src: equal for src in sources_seen}

        # Per-source mean-based normalization
        by_source: dict[str, list[dict[str, Any]]] = {}
        for entry, source in all_items:
            by_source.setdefault(source, []).append(entry)

        for source, entries in by_source.items():
            scores = [e["score"] for e in entries]
            mean_s = sum(scores) / len(scores) if scores else 1.0
            for e in entries:
                e["norm_score"] = e["score"] / mean_s if mean_s > 0 else 1.0

        # Determine which tables qualify for hit_count boost per source.
        # Only tables with above-average score (norm_score >= 1.0) in a source
        # are counted. This prevents low-quality NER matches from inflating scores.
        qualified_sources: dict[str, set[str]] = {}
        for entry, source in all_items:
            table_name = (entry["item"].metadata or {}).get("table_name", "")
            if table_name and entry.get("norm_score", 0) >= 0.95:
                qualified_sources.setdefault(table_name, set()).add(source)

        # Apply source weights and hit count bonus (additive, not multiplicative)
        for entry, source in all_items:
            weight = weights.get(source, 0.5)
            table_name = (entry["item"].metadata or {}).get("table_name", "")
            hit_count = len(qualified_sources.get(table_name, {source}))
            entry["hit_count"] = hit_count
            entry["weighted_score"] = entry["norm_score"] * weight * hit_count

        # Deduplication by table_name (keep highest score per table)
        if self.deduplication:
            seen: dict[str, dict[str, Any]] = {}
            for entry, source in all_items:
                table_name = (entry["item"].metadata or {}).get("table_name", "")
                dedup_key = table_name or str(entry["item"].content)
                if dedup_key not in seen or entry["weighted_score"] > seen[dedup_key]["weighted_score"]:
                    seen[dedup_key] = entry
            merged = list(seen.values())
        else:
            merged = [e for e, _ in all_items]

        # Apply intent-based table boost.
        # The boost compensates for hit_count disadvantage: if the target table
        # has fewer sources than the top-ranked table, the boost makes up the gap.
        # If the target table already has hit_count >= max, only a small bonus is applied.
        if query_text:
            max_hit_count = max((e.get("hit_count", 1) for e in merged), default=1)
            for intent in INTENT_TABLE_BOOSTS:
                if any(re.search(p, query_text) for p in intent["patterns"]):
                    for entry in merged:
                        table_name = (entry["item"].metadata or {}).get("table_name", "")
                        if table_name in intent["boost_tables"]:
                            hit = entry.get("hit_count", 1)
                            if hit < max_hit_count:
                                # Compensate: scale boost to overcome hit_count gap
                                boost = max_hit_count / hit * 1.1
                            else:
                                # Already has max hit_count, small bonus only
                                boost = 1.1
                            entry["weighted_score"] *= boost
                            logger.info(
                                f"  [Reranker] Intent boost: {table_name} "
                                f"x{boost:.2f} (hit={hit}/{max_hit_count}, {intent['reason']})"
                            )

        # Sort by weighted score descending
        merged.sort(key=lambda x: x["weighted_score"], reverse=True)

        # Take top_k
        top_items = [e["item"] for e in merged[: self.top_k]]

        # Update metadata with final scores and hit count
        for item, entry in zip(top_items, merged[: self.top_k]):
            if item.metadata is None:
                item.metadata = {}
            item.metadata["rerank_score"] = entry["weighted_score"]
            item.metadata["hit_count"] = entry.get("hit_count", 1)

        return RetrieverResultModel(items=top_items, source="merged")
