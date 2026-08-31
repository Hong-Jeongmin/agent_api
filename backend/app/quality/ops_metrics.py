"""Operational metrics + threshold alerts, computed from the Run/Message
tables the orchestrator already writes (no extra instrumentation).

Cost is an *estimate*: list prices per model applied to the input/output
token split recorded on each llm Run. Cache reads are counted as input at
10% — close enough for trend/budget alerts, not for invoicing."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from backend.app.core.config import get_settings
from backend.app.core.db import EvalRun, Message, MessageFeedback, Run, Thread

# USD per 1M tokens (input, output) — Anthropic list prices, 2026-06
MODEL_PRICES: dict[str, tuple[float, float]] = {
    "claude-fable-5": (10.0, 50.0),
    "claude-opus-5": (5.0, 25.0),
    "claude-opus-4-8": (5.0, 25.0),
    "claude-sonnet-5": (2.0, 10.0),
    "claude-sonnet-4-6": (3.0, 15.0),
    "claude-haiku-4-5": (1.0, 5.0),
}


def estimate_cost_usd(model: str, input_tokens: int, output_tokens: int, cache_read_tokens: int = 0) -> float:
    price_in, price_out = MODEL_PRICES.get(model, (0.0, 0.0))
    billable_in = max(0, input_tokens - cache_read_tokens) + cache_read_tokens * 0.1
    return round((billable_in * price_in + output_tokens * price_out) / 1_000_000, 4)


def _percentile(values: list[float], p: float) -> float | None:
    if not values:
        return None
    s = sorted(values)
    k = max(0, min(len(s) - 1, round((p / 100) * (len(s) - 1))))
    return round(s[k], 1)


@dataclass
class TurnStats:
    turn_id: str
    day: str
    intent: str
    model: str
    duration_ms: float
    llm_calls: int
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int
    had_error: bool
    fell_back: bool
    no_knowledge_hits: bool


def collect_turns(session: Session, since: datetime) -> list[TurnStats]:
    answers = (session.query(Message).join(Thread, Thread.id == Message.thread_id)
               .filter(Message.role == "assistant", Message.turn_id != "", Message.created_at >= since, Thread.kind != "eval")
               .all())
    if not answers:
        return []
    turn_ids = [m.turn_id for m in answers]
    runs_by_turn: dict[str, list[Run]] = defaultdict(list)
    for r in session.query(Run).filter(Run.turn_id.in_(turn_ids)).all():
        runs_by_turn[r.turn_id].append(r)

    out: list[TurnStats] = []
    for m in answers:
        runs = runs_by_turn.get(m.turn_id, [])
        llm_runs = [r for r in runs if r.kind == "llm"]
        out.append(TurnStats(
            turn_id=m.turn_id, day=m.created_at.date().isoformat(), intent=m.intent or "unknown", model=m.model or "",
            duration_ms=sum(r.duration_ms or 0.0 for r in runs),
            llm_calls=len([r for r in llm_runs if (r.input_tokens or r.tokens_used)]),
            input_tokens=sum(r.input_tokens or 0 for r in runs),
            output_tokens=sum(r.output_tokens or 0 for r in runs),
            cache_read_tokens=sum(r.cache_read_tokens or 0 for r in runs),
            had_error=any(r.status == "error" for r in runs),
            fell_back=any("fallback" in (r.name or "").lower() or "LLM call failed" in (r.output_summary or "") for r in runs),
            no_knowledge_hits=any(r.name == "knowledge.search" and (r.output_summary or "").startswith("0 knowledge") for r in runs),
        ))
    return out


def ops_metrics(session: Session, days: int = 7) -> dict:
    since = datetime.utcnow() - timedelta(days=days)
    turns = collect_turns(session, since)

    by_day: dict[str, list[TurnStats]] = defaultdict(list)
    by_intent: dict[str, list[TurnStats]] = defaultdict(list)
    for t in turns:
        by_day[t.day].append(t)
        by_intent[t.intent].append(t)

    def summarize(ts: list[TurnStats]) -> dict:
        n = len(ts)
        cost = sum(estimate_cost_usd(t.model, t.input_tokens, t.output_tokens, t.cache_read_tokens) for t in ts)
        in_tok = sum(t.input_tokens for t in ts)
        cache = sum(t.cache_read_tokens for t in ts)
        return {
            "turns": n,
            "errors": sum(t.had_error for t in ts),
            "fallbacks": sum(t.fell_back for t in ts),
            "no_knowledge_hits": sum(t.no_knowledge_hits for t in ts),
            "llm_calls": sum(t.llm_calls for t in ts),
            "input_tokens": in_tok,
            "output_tokens": sum(t.output_tokens for t in ts),
            "cache_read_tokens": cache,
            "cache_hit_pct": round(cache / in_tok * 100, 1) if in_tok else None,
            "est_cost_usd": round(cost, 4),
            "p50_latency_ms": _percentile([t.duration_ms for t in ts], 50),
            "p95_latency_ms": _percentile([t.duration_ms for t in ts], 95),
        }

    llm_turns = [t for t in turns if t.model and t.model != "offline-rules"]
    total = summarize(turns)
    total["fallback_rate_pct"] = round(sum(t.fell_back for t in llm_turns) / len(llm_turns) * 100, 1) if llm_turns else None
    total["error_rate_pct"] = round(total["errors"] / total["turns"] * 100, 1) if total["turns"] else None

    return {
        "window_days": days,
        "since": since.isoformat() + "Z",
        "total": total,
        "by_day": [{"day": d, **summarize(ts)} for d, ts in sorted(by_day.items())],
        "by_intent": [{"intent": i, **summarize(ts)} for i, ts in sorted(by_intent.items(), key=lambda kv: -len(kv[1]))],
        "models_in_use": sorted({t.model for t in turns if t.model}),
    }


@dataclass
class Alert:
    severity: str  # warning | critical
    code: str
    message: str
    value: float | None
    threshold: float | None


def active_alerts(session: Session) -> list[Alert]:
    s = get_settings()
    alerts: list[Alert] = []
    m = ops_metrics(session, days=1)
    total = m["total"]

    if total["fallback_rate_pct"] is not None and total["fallback_rate_pct"] > s.alert_fallback_rate_pct:
        alerts.append(Alert("critical", "llm_fallback_rate",
                            f"지난 24h LLM 폴백률 {total['fallback_rate_pct']}% — API 장애/한도 초과 가능성",
                            total["fallback_rate_pct"], s.alert_fallback_rate_pct))
    if total["error_rate_pct"] is not None and total["error_rate_pct"] > s.alert_error_rate_pct:
        alerts.append(Alert("critical", "turn_error_rate", f"지난 24h 턴 오류율 {total['error_rate_pct']}%",
                            total["error_rate_pct"], s.alert_error_rate_pct))
    if total["p95_latency_ms"] is not None and total["p95_latency_ms"] > s.alert_p95_latency_ms:
        alerts.append(Alert("warning", "p95_latency", f"지난 24h p95 응답시간 {total['p95_latency_ms'] / 1000:.0f}s",
                            total["p95_latency_ms"], s.alert_p95_latency_ms))
    day_tokens = total["input_tokens"] + total["output_tokens"]
    if day_tokens > s.alert_daily_token_budget:
        alerts.append(Alert("warning", "daily_token_budget",
                            f"지난 24h 토큰 {day_tokens:,} (예산 {s.alert_daily_token_budget:,}) · 추정 ${total['est_cost_usd']}",
                            float(day_tokens), float(s.alert_daily_token_budget)))

    week_ago = datetime.utcnow() - timedelta(days=7)
    fb = (session.query(MessageFeedback).join(Message, Message.id == MessageFeedback.message_id)
          .join(Thread, Thread.id == Message.thread_id)
          .filter(MessageFeedback.created_at >= week_ago, Thread.kind != "eval").all())
    ups, downs = sum(f.rating == "up" for f in fb), sum(f.rating == "down" for f in fb)
    if ups + downs >= s.alert_min_ratings:
        sat = ups / (ups + downs) * 100
        if sat < s.alert_satisfaction_min_pct:
            alerts.append(Alert("warning", "weekly_satisfaction", f"지난 7일 만족도 {sat:.1f}% (n={ups + downs})",
                                round(sat, 1), s.alert_satisfaction_min_pct))

    latest_eval = (session.query(EvalRun).filter(EvalRun.status == "completed", EvalRun.accuracy_pct.isnot(None))
                   .order_by(EvalRun.finished_at.desc()).first())
    if latest_eval and latest_eval.accuracy_pct < s.alert_accuracy_min_pct:
        alerts.append(Alert("critical", "regression_accuracy",
                            f"최근 회귀 평가 정확도 {latest_eval.accuracy_pct}% (n={latest_eval.n_entries}, {latest_eval.week})",
                            latest_eval.accuracy_pct, s.alert_accuracy_min_pct))
    return alerts


def alerts_payload(session: Session) -> dict:
    alerts = active_alerts(session)
    return {"count": len(alerts), "alerts": [asdict(a) for a in alerts], "checked_at": datetime.utcnow().isoformat() + "Z"}
