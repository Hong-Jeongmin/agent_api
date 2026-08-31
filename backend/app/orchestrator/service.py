"""Thread/turn orchestration: wraps graph.invoke, persists chat Messages, and
turns a langgraph interrupt() into a HitlApproval row the API/UI can surface."""

from __future__ import annotations

import uuid

from langgraph.types import Command
from sqlalchemy.orm import Session

from backend.app.core.db import Artifact, Message, Run
from backend.app.core.serializers import artifact_dict
from backend.app.core.versions import PROMPT_VERSION, current_model
from backend.app.hitl.approval_manager import create_pending, resolve
from backend.app.hitl.policy import ApprovalDecision
from backend.app.orchestrator.graph import get_graph


def _config(thread_id: str, session: Session) -> dict:
    return {"configurable": {"thread_id": thread_id, "session": session}}


def _extract_interrupt(result: dict):
    interrupts = result.get("__interrupt__")
    return interrupts[0] if interrupts else None


def _handle_result(session: Session, thread_id: str, result: dict) -> dict:
    turn_id = result.get("turn_id", "")
    interrupt_obj = _extract_interrupt(result)
    if interrupt_obj is not None:
        payload = interrupt_obj.value
        decision = ApprovalDecision(True, payload.get("risk_level", "High"), payload.get("reason", ""))
        approval = create_pending(
            session, thread_id=thread_id, run_id="", tool_name=payload.get("tool", ""),
            location=payload.get("location", ""), decision=decision,
            request_summary=payload.get("sql_preview", ""), params=payload.get("params", {}),
        )
        return {"status": "awaiting_approval", "approval_id": approval.id, "payload": payload, "turn_id": turn_id}

    answer = result.get("final_answer", "")
    session.add(Message(thread_id=thread_id, role="assistant", content=answer,
                        turn_id=turn_id, intent=result.get("intent", ""),
                        model=current_model(), prompt_version=PROMPT_VERSION))
    session.commit()
    return {"status": "completed", "answer": answer, "turn_id": turn_id,
            "artifacts": turn_artifacts(session, turn_id)}


def turn_artifacts(session: Session, turn_id: str) -> list[dict]:
    """Artifacts produced by this turn's Runs — attached to the final result
    so the chat UI can render previews inline without a second round-trip."""
    run_ids = [r.id for r in session.query(Run.id).filter(Run.turn_id == turn_id).all()]
    if not run_ids:
        return []
    rows = session.query(Artifact).filter(Artifact.run_id.in_(run_ids)).order_by(Artifact.created_at).all()
    return [artifact_dict(a) for a in rows]


def start_turn(session: Session, thread_id: str, user_message: str, turn_id: str | None = None,
               *, eval_mode: bool = False) -> dict:
    turn_id = turn_id or uuid.uuid4().hex[:10]
    session.add(Message(thread_id=thread_id, role="user", content=user_message, turn_id=turn_id))
    session.commit()

    initial_state = {
        "thread_id": thread_id, "turn_id": turn_id, "user_message": user_message, "eval_mode": eval_mode,
        "step_counter": 0, "findings": {}, "knowledge_excerpts": [], "final_answer": "",
    }
    result = get_graph().invoke(initial_state, config=_config(thread_id, session))
    return _handle_result(session, thread_id, result)


def resume_turn(session: Session, thread_id: str, approval_id: str, approved: bool) -> dict:
    resolve(session, approval_id, approved)
    result = get_graph().invoke(Command(resume={"approved": approved}), config=_config(thread_id, session))
    return _handle_result(session, thread_id, result)
