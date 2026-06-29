import re
from loguru import logger

from src.models.schemas import QueryState, NEREntity
from src.services.entity_extraction_service import EntityExtractionService


def sql_assemble_node(state: QueryState) -> dict:
    """Try to assemble SQL from template matching before falling back to LLM generation."""
    logger.info(f"[SQLAssemble] Trying template match for: {state.rewritten_query[:100]}")

    try:
        entity_service = EntityExtractionService()
        # search_sql_match is async, but we're in a sync node
        # Use asyncio.run or just call the sync equivalent
        import asyncio
        matches = asyncio.run(entity_service.search_sql_match(
            query=state.template_query or state.rewritten_query,
            threshold=0.92,
        ))

        if not matches:
            logger.info("[SQLAssemble] No template matches found")
            return {"sql_assembled": False, "generated_sql": ""}

        # Build entity map: type -> word
        entity_map: dict[str, str] = {}
        for e in state.entities:
            if isinstance(e, dict):
                entity_map[e.get("type", "")] = e.get("word", "")
            else:
                entity_map[e.type] = e.word

        # Try each match
        for match in matches:
            sql_template = match.get("sql", "")
            if not sql_template:
                continue

            # Substitute entity values into template placeholders
            assembled = sql_template
            unresolved = set()

            for placeholder in re.findall(r'\{(\w+)\}', assembled):
                if placeholder in entity_map:
                    assembled = assembled.replace(f'{{{placeholder}}}', entity_map[placeholder])
                else:
                    unresolved.add(placeholder)

            if not unresolved:
                logger.info(f"[SQLAssemble] Template matched, SQL: {assembled[:200]}...")
                return {"sql_assembled": True, "generated_sql": assembled}
            else:
                logger.debug(f"[SQLAssemble] Template has unresolved: {unresolved}")

        logger.info("[SQLAssemble] No fully resolvable template found")
        return {"sql_assembled": False, "generated_sql": ""}

    except Exception as e:
        logger.error(f"[SQLAssemble] Error: {e}")
        return {"sql_assembled": False, "generated_sql": ""}
