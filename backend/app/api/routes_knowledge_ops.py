"""Knowledge operations: coverage gaps and document health."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.app.api.deps import get_db
from backend.app.quality.knowledge_ops import docs_health, knowledge_gaps

router = APIRouter(prefix="/knowledge", tags=["knowledge-ops"])


@router.get("/gaps")
def gaps(days: int = 30, limit: int = 100, db: Session = Depends(get_db)) -> dict:
    """Questions the wiki probably doesn't cover (no/low-similarity retrieval,
    clarification, 👎 for missing/irrelevant sources)."""
    return knowledge_gaps(db, days=days, limit=limit)


@router.get("/docs")
def docs(days: int = 30, db: Session = Depends(get_db)) -> dict:
    """Per-document retrieval counts, 👎 co-occurrence, owner/revision date and
    flags: unused · stale · high_down_rate · no_owner."""
    return docs_health(db, days=days)
