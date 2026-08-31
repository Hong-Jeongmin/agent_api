from __future__ import annotations

import json
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from backend.app.core.db import HitlApproval
from backend.app.hitl.policy import ApprovalDecision


def create_pending(
    session: Session,
    *,
    thread_id: str,
    run_id: str,
    tool_name: str,
    location: str,
    decision: ApprovalDecision,
    request_summary: str,
    params: dict,
) -> HitlApproval:
    approval = HitlApproval(
        thread_id=thread_id,
        run_id=run_id,
        tool_name=tool_name,
        location=location,
        risk_level=decision.risk_level,
        reason=decision.reason,
        request_summary=request_summary,
        params_json=json.dumps(params, default=str, ensure_ascii=False),
        status="pending",
    )
    session.add(approval)
    session.commit()
    return approval


def resolve(session: Session, approval_id: str, approved: bool) -> HitlApproval:
    approval = session.get(HitlApproval, approval_id)
    if approval is None:
        raise ValueError(f"No such approval: {approval_id}")
    approval.status = "approved" if approved else "rejected"
    approval.resolved_at = datetime.now(timezone.utc)
    session.commit()
    return approval


def list_pending(session: Session, thread_id: str | None = None) -> list[HitlApproval]:
    q = session.query(HitlApproval).filter(HitlApproval.status == "pending")
    if thread_id:
        q = q.filter(HitlApproval.thread_id == thread_id)
    return q.order_by(HitlApproval.created_at.desc()).all()
