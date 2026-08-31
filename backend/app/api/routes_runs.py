from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.app.api.deps import get_db
from backend.app.core.db import Run
from backend.app.core.serializers import run_dict as _run_dict

router = APIRouter(tags=["runs"])


@router.get("/threads/{thread_id}/runs")
def list_runs(thread_id: str, turn_id: str | None = None, db: Session = Depends(get_db)) -> list[dict]:
    q = db.query(Run).filter(Run.thread_id == thread_id)
    if turn_id:
        q = q.filter(Run.turn_id == turn_id)
    runs = q.order_by(Run.turn_id, Run.step_index).all()
    return [_run_dict(r) for r in runs]


@router.get("/runs/{run_id}")
def get_run(run_id: str, db: Session = Depends(get_db)) -> dict:
    run = db.get(Run, run_id)
    if run is None:
        raise HTTPException(404, "Run not found")
    return _run_dict(run)
