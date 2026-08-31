from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.app.api.deps import get_db
from backend.app.core.db import HitlApproval
from backend.app.hitl import approval_manager
from backend.app.orchestrator import service

router = APIRouter(prefix="/hitl", tags=["hitl"])


class ResolveBody(BaseModel):
    approved: bool


def _approval_dict(a: HitlApproval) -> dict:
    import json
    return {
        "id": a.id, "thread_id": a.thread_id, "tool_name": a.tool_name, "location": a.location,
        "risk_level": a.risk_level, "reason": a.reason, "request_summary": a.request_summary,
        "params": json.loads(a.params_json), "status": a.status, "created_at": a.created_at.isoformat(),
    }


@router.get("/pending")
def list_pending(thread_id: str | None = None, db: Session = Depends(get_db)) -> list[dict]:
    return [_approval_dict(a) for a in approval_manager.list_pending(db, thread_id)]


@router.post("/{approval_id}/resolve")
def resolve_approval(approval_id: str, body: ResolveBody, db: Session = Depends(get_db)) -> dict:
    approval = db.get(HitlApproval, approval_id)
    if approval is None:
        raise HTTPException(404, "Approval not found")
    if approval.status != "pending":
        raise HTTPException(409, f"Approval already {approval.status}")
    return service.resume_turn(db, approval.thread_id, approval_id, body.approved)
