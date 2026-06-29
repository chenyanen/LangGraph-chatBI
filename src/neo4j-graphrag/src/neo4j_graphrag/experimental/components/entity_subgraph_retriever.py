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

import neo4j

from neo4j_graphrag.experimental.components.types import (
    QueryEntities,
    RetrieverResultModel,
)
from neo4j_graphrag.experimental.pipeline.component import Component
from neo4j_graphrag.types import RetrieverResultItem


# Entity types that match too many tables (generic columns present in nearly all tables)
# These are excluded from NER-based table matching to avoid noise
GENERIC_ENTITY_TYPES = frozenset({
    "voltage_level",
    "admin_code_length",
    "temporal_reference_point",
    "duration",
})

# Mapping from NER entity types to actual column names in Neo4j.
# Only add aliases where there is a clear 1:1 semantic equivalence.
# Avoid broad mappings that cause too many tables to match.
ENTITY_TYPE_ALIASES: dict[str, list[str]] = {
    "admin_name": ["province", "province_name", "admin_name", "city", "bureau"],
    "bureau": ["bureau", "bureau_name", "rec_bureau", "branch_company"],
    "company": ["company", "rec_company"],
    "station": ["station", "deicing_device_location", "installation_location", "substation_name", "deicing_station"],
    "substation": ["station", "deicing_device_location", "installation_location", "substation_name", "deicing_station"],
    "line_name": ["line_name", "line_name_new", "rec_linename", "rec_linename_new"],
    "tower_name": ["tower_name", "rec_tower_number", "pole_name", "pole_value"],
}


class EntitySubgraphRetriever(Component):
    """Retrieves table DDLs from Neo4j based on NER entity types.

    Uses NER type (e.g. 'bureau') to find tables that contain columns
    matching that type, then generates DDL statements.

    Args:
        driver: Neo4j driver instance.
        top_k: Maximum number of tables to return.
        neo4j_database: Neo4j database name.
    """

    def __init__(
        self,
        driver: neo4j.Driver,
        top_k: int = 10,
        neo4j_database: Optional[str] = None,
    ) -> None:
        self.driver = driver
        self.top_k = top_k
        self.neo4j_database = neo4j_database

    async def run(self, entities: QueryEntities) -> RetrieverResultModel:
        """Query Neo4j for tables related to NER entity types, return DDLs."""
        if not entities.entities:
            return RetrieverResultModel(items=[], source="ner")

        # Deduplicate types, filtering out generic types that match too many tables
        seen_types: set[str] = set()
        entity_types: list[str] = []
        excluded: set[str] = set()
        for word in entities.entities:
            etype = entities.entity_types.get(word, "")
            if not etype or etype in seen_types:
                continue
            seen_types.add(etype)
            if etype in GENERIC_ENTITY_TYPES:
                excluded.add(etype)
            else:
                entity_types.append(etype)

        if not entity_types:
            logger.info(f"  [NER] All entity types are generic ({excluded}), no specific match")
            return RetrieverResultModel(items=[], source="ner")

        if excluded:
            logger.info(f"  [NER] Using types: {entity_types}, excluded generic: {excluded}")

        # Find tables related to entity types, ranked by match count
        table_infos = self._find_related_tables(entity_types)

        # Generate DDL for each table
        items: list[RetrieverResultItem] = []
        for table_name, table_comment, match_count in table_infos[: self.top_k]:
            ddl = self._generate_ddl(table_name)
            # Score proportional to how many entity types matched this table
            # Cap at 1.0 since aliases may cause match_count > entity type count
            max_match = len(entity_types) if entity_types else 1
            score = min(match_count / max_match, 1.0)
            items.append(
                RetrieverResultItem(
                    content=ddl,
                    metadata={
                        "score": score,
                        "source": "ner",
                        "table_name": table_name,
                        "table_comment": table_comment,
                        "ner_match_count": match_count,
                    },
                )
            )

        return RetrieverResultModel(items=items, source="ner")

    def _find_related_tables(
        self, entity_types: list[str]
    ) -> list[tuple[str, str, int]]:
        """Find Table nodes that have columns matching entity types.

        Uses ENTITY_TYPE_ALIASES to expand NER entity types to actual column names.
        Returns tables sorted by how many distinct entity types they match
        (descending), so tables matching more entity types rank higher.
        """
        # Expand entity types to all possible column names via aliases
        all_col_names: list[str] = []
        for etype in entity_types:
            aliases = ENTITY_TYPE_ALIASES.get(etype, [etype])
            all_col_names.extend(aliases)

        query = """
        MATCH (t:Table)-[:HAS_COLUMN]->(c:Column)
        WHERE c.name IN $col_names
        WITH t, count(DISTINCT c.name) AS match_count
        RETURN t.name AS name, t.comment AS comment, match_count
        ORDER BY match_count DESC, t.name
        """
        with self.driver.session(database=self.neo4j_database) as session:
            result = session.run(query, col_names=all_col_names)
            return [(r["name"], r["comment"], r["match_count"]) for r in result]

    def _generate_ddl(self, table_name: str) -> str:
        """Generate CREATE TABLE DDL for a given table."""
        with self.driver.session(database=self.neo4j_database) as session:
            # Get columns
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

            # Get constraints
            con_result = session.run(
                """
                MATCH (t:Table {name: $name})-[:HAS_CONSTRAINT]->(con:Constraint)
                RETURN con.type AS con_type, con.columns AS con_cols
                """,
                name=table_name,
            )
            constraints = list(con_result)

        # Build DDL
        lines: list[str] = []
        for c in cols:
            nullable = "NULL" if c["nullable"] else "NOT NULL"
            comment = f" -- {c['comment']}" if c["comment"] else ""
            lines.append(f"    {c['col_name']} {c['data_type']} {nullable}{comment}")

        # Add primary key
        for con in constraints:
            if con["con_type"] == "PRIMARY_KEY":
                pk_cols = (
                    con["con_cols"]
                    if isinstance(con["con_cols"], list)
                    else [con["con_cols"]]
                )
                lines.append(f"    PRIMARY KEY ({', '.join(pk_cols)})")

        return f"CREATE TABLE {table_name} (\n" + ",\n".join(lines) + "\n);"
