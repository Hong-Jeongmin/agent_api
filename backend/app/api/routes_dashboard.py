"""7.7 Dashboard 요약."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.app.api.deps import get_db
from backend.app.core.db import Artifact, GoldenDatasetEntry, MessageFeedback, Run

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/summary")
def dashboard_summary(db: Session = Depends(get_db)) -> dict:
    total_runs = db.query(func.count(Run.id)).scalar() or 0
    total_tokens = db.query(func.sum(Run.tokens_used)).scalar() or 0
    avg_duration_ms = db.query(func.avg(Run.duration_ms)).scalar() or 0.0

    location_rows = db.query(Run.location, func.count(Run.id)).group_by(Run.location).all()
    location_counts = {loc: cnt for loc, cnt in location_rows}
    total_located = sum(location_counts.values()) or 1
    location_pct = {loc: round(cnt / total_located * 100, 1) for loc, cnt in location_counts.items()}

    lots_analyzed = db.query(func.count(func.distinct(Run.input_json))).filter(Run.name == "stdf.parse").scalar() or 0
    reports_generated = db.query(func.count(Artifact.id)).filter(Artifact.kind == "File", Artifact.name.like("%report%")).scalar() or 0
    anomalous_wafer_runs = db.query(func.count(Run.id)).filter(Run.name == "yield-analysis").scalar() or 0

    negative_feedback_count = db.query(func.count(MessageFeedback.id)).filter(MessageFeedback.rating == "down").scalar() or 0
    positive_feedback_count = db.query(func.count(MessageFeedback.id)).filter(MessageFeedback.rating == "up").scalar() or 0
    golden_dataset_size = db.query(func.count(GoldenDatasetEntry.id)).scalar() or 0

    return {
        "total_tokens_used": int(total_tokens),
        "total_run_count": int(total_runs),
        "avg_response_time_ms": round(float(avg_duration_ms), 1),
        "location_ratio_pct": location_pct,
        "domain_kpis": {
            "lots_analyzed_this_week": lots_analyzed,
            "yield_analyses_run": anomalous_wafer_runs,
            "reports_generated": reports_generated,
            "positive_feedback_count": positive_feedback_count,
            "negative_feedback_count": negative_feedback_count,
            "golden_dataset_size": golden_dataset_size,
        },
    }
