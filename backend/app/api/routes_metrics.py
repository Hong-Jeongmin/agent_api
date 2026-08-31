"""Weekly quality metrics for the chatbot — the trend view the ops team will
watch after deployment.

satisfaction_pct = 👍 / (👍 + 👎) per ISO week; coverage_pct = rated answers /
all answers (thumbs are sparse — a satisfaction number without its n is
misleading, so both are returned, plus a 4-week rolling satisfaction)."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.app.api.deps import get_db
from backend.app.core.db import EvalRun, GoldenDatasetEntry, Message, MessageFeedback, Thread
from backend.app.quality.ops_metrics import alerts_payload, ops_metrics

router = APIRouter(prefix="/metrics", tags=["metrics"])


@router.get("/ops")
def ops(days: int = 7, db: Session = Depends(get_db)) -> dict:
    """Latency (p50/p95), errors, LLM fallbacks, tokens, prompt-cache hit rate
    and estimated cost — per day and per intent."""
    return ops_metrics(db, days=days)


@router.get("/alerts")
def alerts(db: Session = Depends(get_db)) -> dict:
    """Threshold alerts currently firing (thresholds in Settings.alert_*)."""
    return alerts_payload(db)


def _week_key(d: datetime) -> str:
    iso = d.isocalendar()
    return f"{iso[0]}-W{iso[1]:02d}"


def _week_start(key: str) -> str:
    year, week = key.split("-W")
    return date.fromisocalendar(int(year), int(week), 1).isoformat()


def _pct(num: int, den: int) -> float | None:
    return round(num / den * 100, 1) if den else None


@router.get("/weekly")
def weekly_metrics(weeks: int = 8, db: Session = Depends(get_db)) -> dict:
    since = datetime.utcnow() - timedelta(weeks=weeks + 3)  # +3 so the rolling window has history

    # eval threads are the regression evaluator talking to the bot — not user traffic
    answers = (db.query(Message).join(Thread, Thread.id == Message.thread_id)
               .filter(Message.role == "assistant", Message.created_at >= since, Thread.kind != "eval").all())
    feedback = db.query(MessageFeedback).filter(MessageFeedback.created_at >= since).all()
    fb_by_message = {f.message_id: f for f in feedback}

    buckets: dict[str, dict] = defaultdict(lambda: {
        "answers": 0, "rated": 0, "up": 0, "down": 0,
        "by_intent": defaultdict(lambda: {"answers": 0, "up": 0, "down": 0}),
        "down_reasons": defaultdict(int),
        "versions": defaultdict(int),  # "model @ prompt_version" -> answers, to attribute quality shifts
    })
    for m in answers:
        b = buckets[_week_key(m.created_at)]
        b["answers"] += 1
        b["versions"][f"{m.model or '?'} @ {m.prompt_version or '?'}"] += 1
        intent = m.intent or "unknown"
        b["by_intent"][intent]["answers"] += 1
        f = fb_by_message.get(m.id)
        if f is None:
            continue
        b["rated"] += 1
        b[f.rating] += 1
        b["by_intent"][intent][f.rating] += 1
        if f.rating == "down":
            b["down_reasons"][f.reason or "unspecified"] += 1

    # latest completed regression-eval run per week → accuracy trend
    eval_by_week: dict[str, EvalRun] = {}
    for r in db.query(EvalRun).filter(EvalRun.status == "completed").order_by(EvalRun.finished_at).all():
        eval_by_week[r.week] = r
        buckets.setdefault(r.week, buckets.default_factory())  # a week with only an eval run still shows up

    keys = sorted(buckets)
    rows = []
    for i, k in enumerate(keys):
        b = buckets[k]
        window = [buckets[kk] for kk in keys[max(0, i - 3): i + 1]]
        roll_up = sum(w["up"] for w in window)
        roll_down = sum(w["down"] for w in window)
        ev = eval_by_week.get(k)
        rows.append({
            "week": k, "week_start": _week_start(k),
            "answers": b["answers"], "rated": b["rated"], "up": b["up"], "down": b["down"],
            "satisfaction_pct": _pct(b["up"], b["up"] + b["down"]),
            "coverage_pct": _pct(b["rated"], b["answers"]),
            "rolling_4w_satisfaction_pct": _pct(roll_up, roll_up + roll_down),
            "by_intent": {k2: dict(v) for k2, v in b["by_intent"].items()},
            "down_reasons": dict(b["down_reasons"]),
            "versions": dict(b["versions"]),
            "eval": None if ev is None else {
                "run_id": ev.id, "n_entries": ev.n_entries, "accuracy_pct": ev.accuracy_pct,
                "retrieval_hit_rate_pct": ev.retrieval_hit_rate_pct, "citation_rate_pct": ev.citation_rate_pct,
                "judge_model": ev.judge_model, "model": ev.model, "prompt_version": ev.prompt_version,
            },
        })
    rows = rows[-weeks:]

    golden_status = defaultdict(int)
    for (status,) in db.query(GoldenDatasetEntry.status).all():
        golden_status[status] += 1

    return {
        "weeks": rows,
        "golden_dataset": {"draft": golden_status["draft"], "approved": golden_status["approved"],
                           "applied": golden_status["applied"]},
        "generated_at": datetime.utcnow().isoformat() + "Z",
    }
