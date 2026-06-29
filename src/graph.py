from langgraph.graph import StateGraph, END
from langgraph.types import Send
from loguru import logger

from src.models.schemas import QueryState, QueryIntent
from src.nodes.session_history import load_session_history, save_session_history
from src.nodes.query_rewrite import query_rewrite_node
from src.nodes.intent_classifier import intent_classifier_node
from src.nodes.entity_extraction import entity_extraction_node
from src.nodes.sub_query_decompose import sub_query_decompose_node
from src.nodes.sub_query_processor import process_sub_query
from src.nodes.summary import summary_node
from src.nodes.render_output import render_output_node


def route_after_intent(state: QueryState) -> str:
    if state.intent == QueryIntent.NOT_ICE:
        return "fixed_response"
    return "entity_extraction"


def fan_out_sub_queries(state: QueryState):
    """Fan out to process each sub-query in parallel via Send API."""
    n = len(state.sub_queries) if state.sub_queries else 1
    return [
        Send("process_sub_query", {**state.model_dump(), "sub_query_idx": i})
        for i in range(n)
    ]


def merge_results(state: QueryState) -> dict:
    """Collect parallel branch results into top-level state fields."""
    items = state.sub_query_results
    if not items:
        return {}
    generated_sql = "; ".join(r.generated_sql for r in items if r.generated_sql)
    error = "; ".join(r.error for r in items if r.error)
    # Merge all sub-query results into flat lists for API response
    query_results = []
    table_headers = []
    for r in items:
        query_results.extend(r.query_results)
        for h in r.table_headers:
            if h not in table_headers:
                table_headers.append(h)
    return {
        "generated_sql": generated_sql,
        "query_results": query_results,
        "table_headers": table_headers,
        "error": error,
    }


def fixed_response_node(state: QueryState) -> dict:
    if state.intent == QueryIntent.NOT_ICE:
        return {
            "summary": "该问题不属于防冰场景问题，请重新发问。",
            "rendered_output": "该问题不属于防冰场景问题，请重新发问。",
            "is_finalized": True,
        }
    if state.error:
        return {
            "summary": f"抱歉，查询处理失败：{state.error}",
            "rendered_output": f"抱歉，查询处理失败：{state.error}",
            "is_finalized": True,
        }
    return {
        "summary": "抱歉，无法处理您的请求。",
        "rendered_output": "抱歉，无法处理您的请求。",
        "is_finalized": True,
    }


def build_graph() -> StateGraph:
    workflow = StateGraph(QueryState)

    # Add nodes
    workflow.add_node("load_history", load_session_history)
    workflow.add_node("query_rewrite", query_rewrite_node)
    workflow.add_node("intent_classifier", intent_classifier_node)
    workflow.add_node("entity_extraction", entity_extraction_node)
    workflow.add_node("sub_query_decompose", sub_query_decompose_node)
    workflow.add_node("entry_fan_out", lambda s: {})  # dummy entry for Send
    workflow.add_node("process_sub_query", process_sub_query)
    workflow.add_node("merge_results", merge_results)
    workflow.add_node("summary", summary_node)
    workflow.add_node("render_output", render_output_node)
    workflow.add_node("save_history", save_session_history)
    workflow.add_node("fixed_response", fixed_response_node)

    # Entry
    workflow.set_entry_point("load_history")

    # Linear flow: load → rewrite → classify
    workflow.add_edge("load_history", "query_rewrite")
    workflow.add_edge("query_rewrite", "intent_classifier")

    # Intent routing
    workflow.add_conditional_edges(
        "intent_classifier",
        route_after_intent,
        {"entity_extraction": "entity_extraction", "fixed_response": "fixed_response"},
    )

    # Entity → decompose → fan-out entry
    workflow.add_edge("entity_extraction", "sub_query_decompose")
    workflow.add_edge("sub_query_decompose", "entry_fan_out")

    # Fan-out: parallel sub-query processing
    workflow.add_conditional_edges("entry_fan_out", fan_out_sub_queries)

    # All branches merge here
    workflow.add_edge("process_sub_query", "merge_results")

    # Post-processing
    workflow.add_edge("merge_results", "summary")
    workflow.add_edge("summary", "render_output")
    workflow.add_edge("render_output", "save_history")
    workflow.add_edge("save_history", END)
    workflow.add_edge("fixed_response", END)

    return workflow


def create_app():
    workflow = build_graph()
    app = workflow.compile()
    return app


def build_sql_only_graph() -> StateGraph:
    """Build a partial graph that only generates SQL (no execution, no summary)."""
    workflow = StateGraph(QueryState)

    workflow.add_node("load_history", load_session_history)
    workflow.add_node("query_rewrite", query_rewrite_node)
    workflow.add_node("intent_classifier", intent_classifier_node)
    workflow.add_node("entity_extraction", entity_extraction_node)
    workflow.add_node("sub_query_decompose", sub_query_decompose_node)
    workflow.add_node("entry_fan_out", lambda s: {})
    workflow.add_node("process_sub_query", process_sub_query)
    workflow.add_node("merge_results", merge_results)
    workflow.add_node("fixed_response", fixed_response_node)

    workflow.set_entry_point("load_history")
    workflow.add_edge("load_history", "query_rewrite")
    workflow.add_edge("query_rewrite", "intent_classifier")

    workflow.add_conditional_edges(
        "intent_classifier",
        route_after_intent,
        {"entity_extraction": "entity_extraction", "fixed_response": "fixed_response"},
    )

    workflow.add_edge("entity_extraction", "sub_query_decompose")
    workflow.add_edge("sub_query_decompose", "entry_fan_out")
    workflow.add_conditional_edges("entry_fan_out", fan_out_sub_queries)
    workflow.add_edge("process_sub_query", "merge_results")
    workflow.add_edge("merge_results", END)
    workflow.add_edge("fixed_response", END)

    return workflow


def create_sql_only_app():
    workflow = build_sql_only_graph()
    app = workflow.compile()
    return app
