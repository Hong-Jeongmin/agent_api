"""지식 초안 등록/승인 API와 지식 맵 데이터.

승인 경로가 둘인 이유: `/golden-dataset/*`(routes_feedback)는 "이 질문에는 이렇게
답해야 한다"는 Q&A 교정이고, 여기 `/knowledge/drafts/*`는 ENGR가 쓰는 위키 문서
한 편이다. 둘 다 승인 시 위키 기록 + RAG 재빌드로 끝나지만 만들어지는 문서 모양이
다르다.
"""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.app.api.deps import get_db
from backend.app.core.db import KnowledgeDraft, Message
from backend.app.core.provenance import retrieved_knowledge
from backend.app.knowledge.drafts import (
    DRAFT_DOC_TYPES,
    STATUS_DRAFT,
    STATUS_PUBLISHED,
    STATUS_REJECTED,
    STATUS_SUBMITTED,
    TARGET_CATEGORIES,
    knowledge_graph,
    publish_draft,
    validate_draft,
)
from backend.app.wiki import schema
from backend.app.wiki.repository import load_wiki

router = APIRouter(prefix="/knowledge", tags=["knowledge"])

EDITABLE = (STATUS_DRAFT, STATUS_REJECTED)


class DraftBody(BaseModel):
    title: str = ""
    category: str = "concepts"
    doc_type: str = "concept"
    source_status: str = "compiled-research"
    confidence: str = "medium"
    tags: str = ""
    sources: str = ""
    related: str = ""
    body: str = ""
    author: str = ""


class ReviewBody(BaseModel):
    reviewer: str = ""
    note: str = ""


def _dict(d: KnowledgeDraft, *, with_validation: bool = False) -> dict:
    out = {
        "id": d.id, "origin": d.origin, "status": d.status,
        "source_message_id": d.source_message_id, "thread_id": d.thread_id,
        "title": d.title, "category": d.category, "doc_type": d.doc_type,
        "source_status": d.source_status, "confidence": d.confidence,
        "tags": d.tags, "sources": d.sources, "related": d.related, "body": d.body,
        "author": d.author, "reviewer": d.reviewer, "review_note": d.review_note,
        "doc_path": d.doc_path,
        "published_at": d.published_at.isoformat() if d.published_at else None,
        "created_at": d.created_at.isoformat(),
        "updated_at": d.updated_at.isoformat(),
    }
    if with_validation:
        out["validation"] = validate_draft(d).as_dict()
    return out


def _get(db: Session, draft_id: str) -> KnowledgeDraft:
    draft = db.get(KnowledgeDraft, draft_id)
    if draft is None:
        raise HTTPException(404, "지식 초안을 찾을 수 없습니다.")
    return draft


@router.get("/options")
def options() -> dict:
    """초안 폼이 쓰는 어휘와, 관련 문서로 고를 수 있는 문서 목록.

    링크 대상을 직접 타이핑하면 오타가 곧 깨진 링크가 되므로 목록에서 고르게 한다.
    """
    wiki = load_wiki()
    return {
        "categories": list(TARGET_CATEGORIES),
        "doc_types": list(DRAFT_DOC_TYPES),
        "source_status": list(schema.SOURCE_STATUS),
        "confidence": list(schema.CONFIDENCE),
        "confidence_ko": schema.CONFIDENCE_KO,
        "source_status_ko": schema.SOURCE_STATUS_KO,
        "link_targets": [
            {"slug": slug, "title": doc.title, "category": doc.category}
            for slug, doc in sorted(wiki.docs.items())
        ],
    }


@router.get("/graph")
def graph() -> dict:
    return knowledge_graph()


@router.get("/drafts")
def list_drafts(status: str | None = None, db: Session = Depends(get_db)) -> list[dict]:
    q = db.query(KnowledgeDraft)
    if status:
        q = q.filter(KnowledgeDraft.status == status)
    rows = q.order_by(KnowledgeDraft.updated_at.desc()).all()
    return [_dict(d) for d in rows]


@router.post("/drafts")
def create_draft(body: DraftBody, db: Session = Depends(get_db)) -> dict:
    draft = KnowledgeDraft(origin="manual", **body.model_dump())
    db.add(draft)
    db.commit()
    return _dict(draft, with_validation=True)


@router.post("/drafts/from-message/{message_id}")
def create_from_message(message_id: str, body: DraftBody, db: Session = Depends(get_db)) -> dict:
    """채팅 답변에서 초안을 시작한다 — 답변 본문과 그때 봇이 본 문서를 미리 채워
    ENGR가 백지에서 시작하지 않게 한다."""
    message = db.get(Message, message_id)
    if message is None:
        raise HTTPException(404, "메시지를 찾을 수 없습니다.")
    seen = retrieved_knowledge(db, message.turn_id) if message.turn_id else []
    fields = body.model_dump()
    if not fields.get("body"):
        fields["body"] = message.content
    if not fields.get("related"):
        fields["related"] = "\n".join(dict.fromkeys(
            s["source"].removesuffix(".md") for s in seen if s.get("source")))
    draft = KnowledgeDraft(origin="feedback", source_message_id=message.id,
                           thread_id=message.thread_id, **fields)
    db.add(draft)
    db.commit()
    return _dict(draft, with_validation=True)


@router.get("/drafts/{draft_id}")
def get_draft(draft_id: str, db: Session = Depends(get_db)) -> dict:
    return _dict(_get(db, draft_id), with_validation=True)


@router.put("/drafts/{draft_id}")
def update_draft(draft_id: str, body: DraftBody, db: Session = Depends(get_db)) -> dict:
    draft = _get(db, draft_id)
    if draft.status not in EDITABLE:
        raise HTTPException(409, f"'{draft.status}' 상태의 초안은 수정할 수 없습니다.")
    for k, v in body.model_dump().items():
        setattr(draft, k, v)
    draft.updated_at = datetime.now(timezone.utc)
    db.commit()
    return _dict(draft, with_validation=True)


@router.post("/drafts/{draft_id}/submit")
def submit_draft(draft_id: str, db: Session = Depends(get_db)) -> dict:
    """ENGR 제출. 검증 오류가 있으면 승인 큐에 올리지 않는다 — 오류를 안고 올라간
    초안은 관리자가 고칠 수 없고 되돌아올 뿐이다."""
    draft = _get(db, draft_id)
    if draft.status not in EDITABLE:
        raise HTTPException(409, f"'{draft.status}' 상태의 초안은 제출할 수 없습니다.")
    validation = validate_draft(draft)
    if not validation.publishable:
        raise HTTPException(422, "검증 오류를 먼저 해결하세요: "
                            + "; ".join(i.message for i in validation.errors))
    draft.status = STATUS_SUBMITTED
    draft.review_note = ""
    draft.updated_at = datetime.now(timezone.utc)
    db.commit()
    return _dict(draft, with_validation=True)


@router.post("/drafts/{draft_id}/approve")
def approve_draft(draft_id: str, body: ReviewBody, db: Session = Depends(get_db)) -> dict:
    """관리자 승인 = 위키 기록 + RAG 재색인. 이 시점부터 챗봇이 검색한다."""
    draft = _get(db, draft_id)
    try:
        result = publish_draft(db, draft, reviewer=body.reviewer)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    return {**_dict(draft), **result}


@router.post("/drafts/{draft_id}/reject")
def reject_draft(draft_id: str, body: ReviewBody, db: Session = Depends(get_db)) -> dict:
    draft = _get(db, draft_id)
    if draft.status != STATUS_SUBMITTED:
        raise HTTPException(409, "제출된 초안만 반려할 수 있습니다.")
    if not body.note.strip():
        raise HTTPException(422, "반려 사유를 적어주세요 — 작성자가 무엇을 고쳐야 할지 알 수 있어야 합니다.")
    draft.status = STATUS_REJECTED
    draft.reviewer = body.reviewer
    draft.review_note = body.note.strip()
    draft.updated_at = datetime.now(timezone.utc)
    db.commit()
    return _dict(draft, with_validation=True)


@router.get("/drafts/{draft_id}/preview")
def preview_draft(draft_id: str, db: Session = Depends(get_db)) -> dict:
    """승인 전 관리자가 보는 것 — 실제로 디스크에 쓰일 마크다운 그대로."""
    return validate_draft(_get(db, draft_id)).as_dict()


__all__ = ["router", "STATUS_PUBLISHED"]
