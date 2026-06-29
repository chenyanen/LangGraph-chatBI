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

from typing import Any, Optional
from loguru import logger

try:
    import httpx
except ImportError:
    httpx = None  # type: ignore[assignment]

from neo4j_graphrag.experimental.components.entity_relation_extractor import OnError
from neo4j_graphrag.experimental.components.types import QueryEntities
from neo4j_graphrag.experimental.pipeline.component import Component


DEFAULT_IGNORED_ENTITY_TYPES = frozenset({"bureau_code", "bureau_code_length"})


class NERQueryExtractor(Component):
    """Extracts entities from a query string using an external NER HTTP API.

    Args:
        url: The NER API endpoint URL.
        lower_threshold: Confidence threshold for entity detection.
        link_entity_lower_threshold: Confidence threshold for entity linking.
        ignored_entity_types: NER entity types to exclude.
        timeout: HTTP request timeout in seconds.
        on_error: What to do when an error occurs.
    """

    def __init__(
        self,
        url: str,
        lower_threshold: float = 0.9,
        link_entity_lower_threshold: float = 0.9,
        entity_source: str = "final_entity",
        ignored_entity_types: Optional[set[str]] = None,
        timeout: float = 30.0,
        on_error: OnError = OnError.IGNORE,
    ) -> None:
        if httpx is None:
            raise ImportError(
                "httpx is required for NERQueryExtractor. "
                "Install it with: pip install httpx"
            )
        self.url = url
        self.lower_threshold = lower_threshold
        self.link_entity_lower_threshold = link_entity_lower_threshold
        self.entity_source = entity_source
        self.ignored_entity_types = (
            ignored_entity_types
            if ignored_entity_types is not None
            else DEFAULT_IGNORED_ENTITY_TYPES
        )
        self.timeout = timeout
        self.on_error = on_error
        self._client = httpx.AsyncClient(timeout=timeout)

    async def close(self) -> None:
        await self._client.aclose()

    async def run(self, query_text: str) -> QueryEntities:
        """Call NER API and extract entity names from the query."""
        try:
            response = await self._client.post(
                self.url,
                params={
                    "query": query_text,
                    "lower_threshold": self.lower_threshold,
                    "link_entity_lower_threshold": self.link_entity_lower_threshold,
                },
                json={
                    "query": query_text,
                    "lower_threshold": self.lower_threshold,
                    "link_entity_lower_threshold": self.link_entity_lower_threshold,
                },
            )
            response.raise_for_status()
            data = response.json()
        except Exception as e:
            if self.on_error == OnError.RAISE:
                raise
            logger.warning(f"NER API request failed: {e}")
            return QueryEntities(entities=[], query_text=query_text)

        return self._parse_entities(data, query_text)

    def _parse_entities(self, data: dict[str, Any], query_text: str) -> QueryEntities:
        """Parse NER API response into QueryEntities."""
        try:
            location_info = data["result"][self.entity_source]["location_info"]

            # repick entities
            hidden_types: list[str] = ["start_time", "end_time", "start_date",
                                       "end_date"]

            if location_info:
                tmp = []
                for inline in location_info:
                    if inline and inline.get("type") and inline.get("type") not in hidden_types:
                        if inline.get("type") == "admin":
                            inline["type"] = "admin_name"
                        tmp.append(inline)

                location_info = tmp

        except (KeyError, TypeError) as e:
            logger.warning(f"Unexpected NER response structure: {e}")
            return QueryEntities(entities=[], query_text=query_text)

        entities: list[str] = []
        entity_types: dict[str, str] = {}
        confidences: dict[str, float] = {}
        seen: set[str] = set()

        for item in location_info:
            etype = item.get("type", "")
            if etype in self.ignored_entity_types:
                continue
            word = str(item.get("word", ""))
            if not word or word in seen:
                continue
            seen.add(word)
            entities.append(word)
            entity_types[word] = etype
            confidences[word] = item.get("confidence", 1.0)

        return QueryEntities(
            entities=entities,
            entity_types=entity_types,
            query_text=query_text,
            confidences=confidences,
        )
