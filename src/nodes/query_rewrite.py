import re
from datetime import datetime
from loguru import logger

from src.models.schemas import QueryState, QueryRewriteResult
from src.services.llm_service import get_llm_node

# Anaphora patterns: queries that reference previous context
_ANAPHORA_PATTERNS = [
    r'^那',
    r'^这个',
    r'^那个',
    r'^同样的',
    r'^一样的',
    r'呢$',
    r'^还有',
    r'^再查',
    r'^再看',
    r'^另外',
    r'^也查',
    r'^顺便',
]


def _detect_anaphora(query: str) -> bool:
    """Detect if the query contains anaphoric expressions referencing prior context."""
    q = query.strip()
    for p in _ANAPHORA_PATTERNS:
        if re.search(p, q):
            return True
    return False


def query_rewrite_node(state: QueryState) -> dict:
    """Rewrite the user query based on conversation history for context resolution."""
    logger.info(f"[QueryRewrite] Input query: {state.query}")

    chain = get_llm_node(
        prompt_file="query_rewrite.txt",
        user_template_file="query_rewrite_user.txt",
        response_model=QueryRewriteResult,
        temperature=0.7,
    )

    # Format conversation history for the prompt (most recent first)
    history_text = ""
    last_rewritten_query = ""
    if state.conversation_history:
        turns = list(reversed(state.conversation_history))
        for i, turn in enumerate(turns):
            prefix = "[最近一轮] " if i == 0 else ""
            rewritten = turn.get("rewritten_query", turn.get("query", ""))
            history_text += f"{prefix}用户问题：{turn.get('query', '')}\n{prefix}改写问题：{rewritten}\n"
        # Extract rewritten_query from the most recent turn
        last_rewritten_query = turns[0].get("rewritten_query", "")
    else:
        history_text = "无历史对话"

    # Anaphora detection: if the query references prior context, provide the
    # last rewritten query explicitly to guide the LLM
    has_anaphora = _detect_anaphora(state.query)
    if has_anaphora and last_rewritten_query:
        logger.info(f"[QueryRewrite] Anaphora detected, last_rewritten: {last_rewritten_query}")
    else:
        last_rewritten_query = ""

    try:
        result = chain.invoke({
            "query": state.query,
            "history": history_text,
            "last_rewritten_query": last_rewritten_query,
        })
        logger.info(f"[QueryRewrite] Result: {result}")
        is_related = str(result.get("if_related", "0"))
        rewritten = result.get("query_rewrite", state.query)
        return {
            "rewritten_query": rewritten,
            "is_related": is_related,
        }
    except Exception as e:
        logger.error(f"[QueryRewrite] Error: {e}")
        return {
            "rewritten_query": state.query,
            "is_related": "1",
        }
