"""사용자 만족도 로그(MessageFeedback) + 답변 근거(provenance) + Golden Dataset 검수 루프.

👎 한 건은 (1) 사유와 함께 저장되고 (2) 그 답변이 무엇을 검색해 답했는지(provenance)를 첨부한
golden-dataset draft를 자동 생성해 검수 큐에 들어간다. 검수자는 root_cause를 고르고 답을 교정 →
approve → apply(위키 문서화 + RAG 재빌드 → 이후 같은 질문은 검증 답변으로 서빙)."""

from __future__ import annotations

import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.app.api.deps import get_db
from backend.app.core.db import FEEDBACK_REASONS, GOLDEN_ROOT_CAUSES, GoldenDatasetEntry, Message, MessageFeedback
from backend.app.core.provenance import message_provenance, retrieved_knowledge
from backend.app.rag.golden import apply_entry

router = APIRouter(tags=["feedback"])


class FeedbackBody(BaseModel):
    rating: str  # "up" | "down"
    reason: str = ""  # one of FEEDBACK_REASONS (down only)
    comment: str = ""


class GoldenDatasetBody(BaseModel):
    source_message_id: str
    corrected_answer: str = ""
    reviewer: str = ""
    tags: str = ""


class GoldenUpdateBody(BaseModel):
    corrected_answer: str | None = None
    reviewer: str | None = None
    tags: str | None = None
    root_cause: str | None = None
    expected_sources: str | None = None


def _feedback_dict(f: MessageFeedback) -> dict:
    return {
        "id": f.id, "message_id": f.message_id, "thread_id": f.thread_id,
        "rating": f.rating, "reason": f.reason, "comment": f.comment, "created_at": f.created_at.isoformat(),
    }


def _golden_dict(g: GoldenDatasetEntry) -> dict:
    return {
        "id": g.id, "source_message_id": g.source_message_id, "thread_id": g.thread_id,
        "user_question": g.user_question, "bad_answer": g.bad_answer, "corrected_answer": g.corrected_answer,
        "reviewer": g.reviewer, "status": g.status, "tags": g.tags,
        "feedback_reason": g.feedback_reason, "root_cause": g.root_cause,
        "retrieved_sources": json.loads(g.retrieved_sources_json or "[]"),
        "expected_sources": g.expected_sources,
        "applied_at": g.applied_at.isoformat() if g.applied_at else None,
        "created_at": g.created_at.isoformat(), "updated_at": g.updated_at.isoformat(),
    }


def _preceding_user_question(db: Session, message: Message) -> str:
    prev = (
        db.query(Message)
        .filter(Message.thread_id == message.thread_id, Message.role == "user", Message.created_at < message.created_at)
        .order_by(Message.created_at.desc())
        .first()
    )
    return prev.content if prev else ""


def _new_draft(db: Session, message: Message, *, corrected_answer: str = "", reviewer: str = "",
               tags: str = "", feedback_reason: str = "") -> GoldenDatasetEntry:
    entry = GoldenDatasetEntry(
        source_message_id=message.id,
        thread_id=message.thread_id,
        user_question=_preceding_user_question(db, message),
        bad_answer=message.content,
        corrected_answer=corrected_answer,
        reviewer=reviewer,
        tags=tags,
        feedback_reason=feedback_reason,
        retrieved_sources_json=json.dumps(retrieved_knowledge(db, message.turn_id), ensure_ascii=False),
        status="draft",
    )
    db.add(entry)
    db.commit()
    return entry


@router.post("/messages/{message_id}/feedback")
def create_feedback(message_id: str, body: FeedbackBody, db: Session = Depends(get_db)) -> dict:
    if body.rating not in ("up", "down"):
        raise ValueError("rating must be 'up' or 'down'")
    if body.reason and body.reason not in FEEDBACK_REASONS:
        raise ValueError(f"reason must be one of {FEEDBACK_REASONS}")
    message = db.get(Message, message_id)
    if message is None:
        raise HTTPException(404, "Message not found")

    feedback = MessageFeedback(message_id=message_id, thread_id=message.thread_id, rating=body.rating,
                               reason=body.reason if body.rating == "down" else "", comment=body.comment)
    db.add(feedback)
    db.commit()

    result = _feedback_dict(feedback)
    if body.rating == "down" and message.role == "assistant":
        # every 👎 lands in the review queue exactly once, with what the bot saw attached
        existing = db.query(GoldenDatasetEntry).filter(GoldenDatasetEntry.source_message_id == message_id).first()
        entry = existing or _new_draft(db, message, feedback_reason=body.reason)
        result["golden_entry_id"] = entry.id
    return result


@router.get("/threads/{thread_id}/feedback")
def list_thread_feedback(thread_id: str, db: Session = Depends(get_db)) -> list[dict]:
    rows = db.query(MessageFeedback).filter(MessageFeedback.thread_id == thread_id).order_by(MessageFeedback.created_at.desc()).all()
    return [_feedback_dict(f) for f in rows]


@router.get("/messages/{message_id}/provenance")
def get_provenance(message_id: str, db: Session = Depends(get_db)) -> dict:
    message = db.get(Message, message_id)
    if message is None:
        raise HTTPException(404, "Message not found")
    return message_provenance(db, message)


@router.post("/golden-dataset")
def create_golden_entry(body: GoldenDatasetBody, db: Session = Depends(get_db)) -> dict:
    message = db.get(Message, body.source_message_id)
    if message is None:
        raise HTTPException(404, "Source message not found")
    if message.role != "assistant":
        raise ValueError("source_message_id must refer to an assistant message (the bad answer)")
    entry = _new_draft(db, message, corrected_answer=body.corrected_answer, reviewer=body.reviewer, tags=body.tags)
    return _golden_dict(entry)


@router.get("/golden-dataset")
def list_golden_entries(status: str | None = None, db: Session = Depends(get_db)) -> list[dict]:
    q = db.query(GoldenDatasetEntry)
    if status:
        q = q.filter(GoldenDatasetEntry.status == status)
    rows = q.order_by(GoldenDatasetEntry.created_at.desc()).all()
    return [_golden_dict(g) for g in rows]


@router.get("/golden-dataset/{entry_id}")
def get_golden_entry(entry_id: str, db: Session = Depends(get_db)) -> dict:
    entry = db.get(GoldenDatasetEntry, entry_id)
    if entry is None:
        raise HTTPException(404, "Golden dataset entry not found")
    return _golden_dict(entry)


@router.put("/golden-dataset/{entry_id}")
def update_golden_entry(entry_id: str, body: GoldenUpdateBody, db: Session = Depends(get_db)) -> dict:
    entry = db.get(GoldenDatasetEntry, entry_id)
    if entry is None:
        raise HTTPException(404, "Golden dataset entry not found")
    if body.root_cause is not None and body.root_cause not in ("", *GOLDEN_ROOT_CAUSES):
        raise ValueError(f"root_cause must be one of {GOLDEN_ROOT_CAUSES}")
    for field in ("corrected_answer", "reviewer", "tags", "root_cause", "expected_sources"):
        value = getattr(body, field)
        if value is not None:
            setattr(entry, field, value)
    entry.updated_at = datetime.now(timezone.utc)
    db.commit()
    return _golden_dict(entry)


@router.post("/golden-dataset/{entry_id}/approve")
def approve_golden_entry(entry_id: str, db: Session = Depends(get_db)) -> dict:
    entry = db.get(GoldenDatasetEntry, entry_id)
    if entry is None:
        raise HTTPException(404, "Golden dataset entry not found")
    if not entry.corrected_answer.strip():
        raise ValueError("corrected_answer is required before approval")
    entry.status = "approved"
    entry.updated_at = datetime.now(timezone.utc)
    db.commit()
    return _golden_dict(entry)


@router.post("/golden-dataset/{entry_id}/apply")
def apply_golden_entry(entry_id: str, db: Session = Depends(get_db)) -> dict:
    """Write the verified Q&A into the knowledge wiki and rebuild the RAG
    index — after this the bot can retrieve it, and near-duplicate questions
    are answered with the verified text directly."""
    entry = db.get(GoldenDatasetEntry, entry_id)
    if entry is None:
        raise HTTPException(404, "Golden dataset entry not found")
    result = apply_entry(db, entry)
    return {**_golden_dict(entry), **result}
