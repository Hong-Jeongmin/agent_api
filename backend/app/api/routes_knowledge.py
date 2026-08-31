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
from backend.app.rag.ingest import _chunks_for
from backend.app.wiki import schema
from backend.app.wiki.lint import lint_doc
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


@router.get("/documents/{doc_path:path}")
def document(doc_path: str) -> dict:
    """위키에 실제로 들어 있는 문서 한 편 — 본문·frontmatter·양방향 링크.

    지식 테이블과 지식 맵이 같은 이 응답을 열어 보므로, 표에서 고른 문서와 맵에서
    누른 노드가 같은 화면으로 이어진다. `chunks`는 이 문서가 검색 색인에서 차지하는
    조각 수로, 문서와 챗봇이 실제로 검색하는 단위를 연결해 준다.
    """
    wiki = load_wiki()
    doc = wiki.get(doc_path.removesuffix(".md"))
    if doc is None:
        raise HTTPException(404, f"위키 문서를 찾을 수 없습니다: {doc_path}")

    related = []
    for target in doc.related:
        resolved = wiki.resolve(target)
        related.append({
            "target": target,
            "slug": resolved,
            "title": wiki.docs[resolved].title if resolved else None,
        })
    backlinks = [{"slug": s, "title": wiki.docs[s].title} for s in wiki.backlinks.get(doc.slug, [])]
    indexed = doc.category not in schema.RETRIEVAL_EXCLUDED_CATEGORIES

    return {
        "path": doc.path, "slug": doc.slug, "title": doc.title, "category": doc.category,
        "doc_type": doc.type, "source_status": doc.source_status, "confidence": doc.confidence,
        "tags": doc.tags, "sources": doc.sources, "owner": doc.owner, "updated": doc.updated,
        "generated": doc.generated, "has_frontmatter": doc.has_frontmatter,
        "indexed": indexed,
        "chunks": len(_chunks_for(doc)) if indexed else 0,
        "size_chars": len(doc.body),
        "body": doc.body,
        "related": related,
        "backlinks": backlinks,
        "issues": [{"severity": i.severity, "code": i.code, "message": i.message}
                   for i in lint_doc(wiki, doc)],
    }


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


@router.delete("/drafts/{draft_id}")
def delete_draft(draft_id: str, db: Session = Depends(get_db)) -> dict:
    """작성 중·반려 상태의 초안만 삭제한다.

    승인된(published) 초안을 지우면 위키 파일은 그대로 남아 챗봇이 계속 인용하는데
    화면에서는 사라져 추적이 끊긴다. 심사 중(submitted)인 것도 관리자가 보고 있는
    사이 사라지면 안 되므로, 먼저 반려를 받아 편집 상태로 돌아와야 한다.
    """
    draft = _get(db, draft_id)
    if draft.status not in EDITABLE:
        raise HTTPException(
            409,
            "승인된 지식은 삭제할 수 없습니다 (위키 문서가 남아 추적이 끊깁니다)."
            if draft.status == STATUS_PUBLISHED
            else "승인 심사 중인 초안은 삭제할 수 없습니다 — 반려를 받은 뒤 삭제하세요.",
        )
    db.delete(draft)
    db.commit()
    return {"id": draft_id, "deleted": True}


@router.get("/drafts/{draft_id}/preview")
def preview_draft(draft_id: str, db: Session = Depends(get_db)) -> dict:
    """승인 전 관리자가 보는 것 — 실제로 디스크에 쓰일 마크다운 그대로."""
    return validate_draft(_get(db, draft_id)).as_dict()


__all__ = ["router", "STATUS_PUBLISHED"]
