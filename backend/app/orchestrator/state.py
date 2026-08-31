from __future__ import annotations

from typing import Any, TypedDict


class GraphState(TypedDict, total=False):
    thread_id: str
    turn_id: str
    user_message: str
    intent: str  # yield_analysis | domain_qa | smart_report | db_action | chip_analysis | data_gathering | lot_comparison
    lot_id: str | None
    lot_ids: list[str]
    chip_id: str | None
    date_range: tuple[str, str] | None
    history_text: str  # recent thread messages (planner/agentic-loop memory)
    eval_mode: bool  # regression evaluation: bypass the verified-answer cache so generation itself is measured
    step_counter: int
    findings: dict[str, Any]
    knowledge_excerpts: list[dict]
    final_answer: str
    pending_db_action: dict | None


def next_step(state: GraphState) -> int:
    state["step_counter"] = state.get("step_counter", 0) + 1
    return state["step_counter"]
