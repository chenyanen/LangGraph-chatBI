from __future__ import annotations

from typing import Any, Optional
from loguru import logger

import neo4j
from pydantic import Field

from neo4j_graphrag.experimental.pipeline.component import Component, DataModel



class TableRelationResult(DataModel):
    """表间关系结果。"""

    relations: list[dict[str, Any]] = Field(default_factory=list)


class TableRelationRetriever(Component):
    """查询检索到的表之间的 SHARES_COLUMN 关联关系。"""

    def __init__(
        self,
        driver: neo4j.Driver,
        neo4j_database: Optional[str] = None,
    ) -> None:
        self.driver = driver
        self.neo4j_database = neo4j_database

    async def run(self, table_names: list[str]) -> TableRelationResult:
        if len(table_names) < 2:
            return TableRelationResult(relations=[])

        query = """
        MATCH (c1:Column)-[:SHARES_COLUMN]->(c2:Column)
        MATCH (t1:Table)-[:HAS_COLUMN]->(c1)
        MATCH (t2:Table)-[:HAS_COLUMN]->(c2)
        WHERE t1.name IN $tables AND t2.name IN $tables AND t1.name < t2.name
        RETURN t1.name AS table1, t2.name AS table2,
               collect(c1.name) AS shared_columns, count(*) AS shared_count
        ORDER BY shared_count DESC
        """

        with self.driver.session(database=self.neo4j_database) as session:
            result = session.run(query, tables=table_names)
            relations = [
                {
                    "table1": record["table1"],
                    "table2": record["table2"],
                    "shared_columns": record["shared_columns"],
                    "shared_count": record["shared_count"],
                }
                for record in result
            ]

        return TableRelationResult(relations=relations)
