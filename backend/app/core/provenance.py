"""Answer provenance: everything that went into one assistant message —
intent, planner decision, retrieved knowledge chunks (source + excerpt),
tool/skill runs, tokens, latency. Joined via Message.turn_id → Run.turn_id →
Artifact.run_id. This is what the 👎 review queue attaches to a golden-dataset
draft and what log analysis reads."""

from __future__ import annotations

import json

from sqlalchemy.orm import Session

from backend.app.core.db import Artifact, Message, Run


def turn_runs(session: Session, turn_id: str) -> list[Run]:
    if not turn_id:
        return []
    return session.query(Run).filter(Run.turn_id == turn_id).order_by(Run.step_index).all()


def retrieved_knowledge(session: Session, turn_id: str) -> list[dict]:
    """Knowledge chunks the bot saw during this turn (from knowledge.search
    artifacts), de-duplicated by (source, excerpt)."""
    runs = turn_runs(session, turn_id)
    run_ids = [r.id for r in runs if r.name == "knowledge.search"]
    if not run_ids:
        return []
    arts = session.query(Artifact).filter(Artifact.run_id.in_(run_ids)).order_by(Artifact.created_at).all()
    seen: set[tuple[str, str]] = set()
    out: list[dict] = []
    for a in arts:
        for p in json.loads(a.preview_json or "[]"):
            key = (p.get("source", ""), p.get("excerpt", "")[:80])
            if key in seen:
                continue
            seen.add(key)
            out.append({"source": p.get("source", ""), "category": p.get("category", ""), "excerpt": p.get("excerpt", "")})
    return out


def message_provenance(session: Session, message: Message) -> dict:
    runs = turn_runs(session, message.turn_id)
    planner = next((r for r in runs if r.name.startswith("Planner")), None)
    llm_runs = [r for r in runs if r.kind == "llm"]
    return {
        "message_id": message.id,
        "turn_id": message.turn_id,
        "intent": message.intent,
        "planner_summary": planner.output_summary if planner else "",
        "retrieved_knowledge": retrieved_knowledge(session, message.turn_id),
        "run_count": len(runs),
        "tool_names": [r.name for r in runs if r.kind in ("tool", "skill")],
        "planner_steps": [r.output_summary for r in llm_runs if r.name.startswith("Analysis Planner")],
        "tokens_used": sum(r.tokens_used or 0 for r in runs),
        "duration_ms": round(sum(r.duration_ms or 0.0 for r in runs), 1),
        "errors": [f"{r.name}: {r.error}" for r in runs if r.status == "error"],
    }
