from __future__ import annotations

import sqlite3

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph

from backend.app.core.config import get_settings
from backend.app.orchestrator import nodes
from backend.app.orchestrator.state import GraphState

_graph = None


def _checkpointer() -> SqliteSaver:
    """Durable checkpoints next to hub.sqlite — a pending HITL interrupt must
    survive a server restart (MemorySaver lost every awaiting approval on
    reload). check_same_thread=False because the SSE endpoint runs the graph on
    a worker thread; SqliteSaver serializes access with its own lock."""
    settings = get_settings()
    settings.hub_db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(settings.hub_db_path.parent / "checkpoints.sqlite", check_same_thread=False)
    saver = SqliteSaver(conn)
    saver.setup()
    return saver


def build_graph():
    builder = StateGraph(GraphState)
    builder.add_node("planner", nodes.planner_node)
    builder.add_node("yield_analysis", nodes.yield_analysis_node)
    builder.add_node("domain_qa", nodes.domain_qa_node)
    builder.add_node("smart_report", nodes.smart_report_node)
    builder.add_node("db_action", nodes.db_action_node)
    builder.add_node("chip_analysis", nodes.chip_analysis_node)
    builder.add_node("data_gathering", nodes.data_gathering_node)
    builder.add_node("lot_comparison", nodes.lot_comparison_node)
    builder.add_node("synthesize", nodes.synthesize_node)

    builder.add_edge(START, "planner")
    builder.add_conditional_edges("planner", nodes.route_intent, {
        "yield_analysis": "yield_analysis",
        "domain_qa": "domain_qa",
        "smart_report": "smart_report",
        "db_action": "db_action",
        "chip_analysis": "chip_analysis",
        "data_gathering": "data_gathering",
        "lot_comparison": "lot_comparison",
        # planner already wrote the clarifying question into final_answer
        "clarify": "synthesize",
    })
    for node in ("yield_analysis", "domain_qa", "smart_report", "db_action", "chip_analysis",
                 "data_gathering", "lot_comparison"):
        builder.add_edge(node, "synthesize")
    builder.add_edge("synthesize", END)

    return builder.compile(checkpointer=_checkpointer())


def get_graph():
    global _graph
    if _graph is None:
        _graph = build_graph()
    return _graph
