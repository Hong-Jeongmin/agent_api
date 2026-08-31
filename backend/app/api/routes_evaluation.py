"""Regression evaluation runs (golden dataset → bot re-answer → judge)."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.app.api.deps import get_db
from backend.app.core.db import EvalResult, EvalRun
from backend.app.quality.evaluation import run_evaluation

router = APIRouter(prefix="/evaluation", tags=["evaluation"])


class RunBody(BaseModel):
    max_entries: int | None = None
    intents: list[str] | None = None


def _run_dict(r: EvalRun) -> dict:
    return {
        "id": r.id, "week": r.week, "status": r.status, "judge_model": r.judge_model, "n_entries": r.n_entries,
        "accuracy_pct": r.accuracy_pct, "retrieval_hit_rate_pct": r.retrieval_hit_rate_pct,
        "citation_rate_pct": r.citation_rate_pct, "notes": r.notes,
        "started_at": r.started_at.isoformat(), "finished_at": r.finished_at.isoformat() if r.finished_at else None,
    }


def _result_dict(x: EvalResult) -> dict:
    return {
        "id": x.id, "entry_id": x.entry_id, "thread_id": x.thread_id, "turn_id": x.turn_id, "intent": x.intent,
        "question": x.question, "reference_answer": x.reference_answer, "bot_answer": x.bot_answer,
        "factual_score": x.factual_score, "citation_correct": x.citation_correct, "retrieval_hit": x.retrieval_hit,
        "expected_sources": x.expected_sources, "retrieved_sources": json.loads(x.retrieved_sources_json or "[]"),
        "missing_points": json.loads(x.missing_points_json or "[]"),
        "hallucinations": json.loads(x.hallucinations_json or "[]"),
        "judge_rationale": x.judge_rationale, "duration_ms": round(x.duration_ms, 1), "error": x.error,
    }


@router.post("/run")
def start_run(body: RunBody | None = None, db: Session = Depends(get_db)) -> dict:
    body = body or RunBody()
    summary = run_evaluation(db, max_entries=body.max_entries, intents=body.intents)
    run = db.get(EvalRun, summary.run_id)
    return _run_dict(run)


@router.get("/runs")
def list_runs(limit: int = 20, db: Session = Depends(get_db)) -> list[dict]:
    rows = db.query(EvalRun).order_by(EvalRun.started_at.desc()).limit(limit).all()
    return [_run_dict(r) for r in rows]


@router.get("/runs/{run_id}")
def get_run(run_id: str, db: Session = Depends(get_db)) -> dict:
    run = db.get(EvalRun, run_id)
    if run is None:
        raise HTTPException(404, "Evaluation run not found")
    results = db.query(EvalResult).filter(EvalResult.run_id == run_id).order_by(EvalResult.created_at).all()
    return {**_run_dict(run), "results": [_result_dict(x) for x in results]}
