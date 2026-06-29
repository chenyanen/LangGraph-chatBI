from datetime import datetime
from loguru import logger

from src.models.schemas import QueryState, NEREntity
from src.services.entity_extraction_service import EntityExtractionService


async def entity_extraction_node(state: QueryState) -> dict:
    """Extract named entities (time, region, voltage, etc.) from the query."""
    logger.info(f"[EntityExtraction] Input: {state.rewritten_query}")

    entity_service = EntityExtractionService()
    entities = await entity_service.extract_entities(state.rewritten_query)

    # Generate template query by replacing entity values with placeholders
    template_query = state.rewritten_query
    for entity in sorted(entities, key=lambda e: e.start or 0, reverse=True):
        if entity.start is not None and entity.end is not None:
            placeholder = "{" + entity.type + "}"
            template_query = template_query[:entity.start] + placeholder + template_query[entity.end:]

    logger.info(f"[EntityExtraction] Entities: {len(entities)}, Template: {template_query}")
    return {
        "entities": [e.model_dump() for e in entities],
        "template_query": template_query,
    }
