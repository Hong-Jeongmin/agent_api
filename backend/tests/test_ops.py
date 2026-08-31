"""Operational metrics, alerts, version stamps, knowledge-ops reports."""

from datetime import datetime, timedelta

from backend.app.api import routes_feedback as fb
from backend.app.api import routes_knowledge_ops as ko
from backend.app.api import routes_metrics as mx
from backend.app.core.config import get_settings
from backend.app.core.db import EvalRun, Message, MessageFeedback, Run
from backend.app.core.versions import PROMPT_VERSION
from backend.app.orchestrator import service
from backend.app.quality.ops_metrics import active_alerts, estimate_cost_usd


def test_answers_are_stamped_with_model_and_prompt_version(session, thread):
    result = service.start_turn(session, thread.id, "STDF가 뭐야?")
    m = session.query(Message).filter(Message.turn_id == result["turn_id"], Message.role == "assistant").one()
    assert m.model == "offline-rules" and m.prompt_version == PROMPT_VERSION
    wk = mx.weekly_metrics(weeks=1, db=session)["weeks"][-1]
    assert wk["versions"] == {f"offline-rules @ {PROMPT_VERSION}": 1}


def test_cost_estimate_uses_model_prices_and_cache_discount():
    assert estimate_cost_usd("claude-opus-5", 1_000_000, 0) == 5.0
    assert estimate_cost_usd("claude-opus-5", 0, 1_000_000) == 25.0
    assert estimate_cost_usd("claude-opus-5", 1_000_000, 0, cache_read_tokens=1_000_000) == 0.5
    assert estimate_cost_usd("offline-rules", 5000, 5000) == 0.0


def test_ops_metrics_aggregate_turns_by_day_and_intent(session, thread):
    r1 = service.start_turn(session, thread.id, "STDF가 뭐야?")
    r2 = service.start_turn(session, thread.id, "LOT ABC123 데이터 수집해줘")
    # pretend one llm run cost tokens on a real model
    run = session.query(Run).filter(Run.turn_id == r1["turn_id"], Run.kind == "llm").first()
    run.input_tokens, run.output_tokens, run.cache_read_tokens = 1000, 200, 500
    session.query(Message).filter(Message.turn_id == r1["turn_id"], Message.role == "assistant").update({"model": "claude-opus-5"})
    session.commit()

    data = mx.ops(days=7, db=session)
    assert data["total"]["turns"] == 2
    assert data["total"]["errors"] == 0 and data["total"]["fallbacks"] == 0
    assert data["total"]["input_tokens"] == 1000 and data["total"]["cache_read_tokens"] == 500
    assert data["total"]["cache_hit_pct"] == 50.0
    assert data["total"]["est_cost_usd"] > 0
    assert data["total"]["p95_latency_ms"] >= data["total"]["p50_latency_ms"] > 0
    intents = {row["intent"] for row in data["by_intent"]}
    assert {"domain_qa", "data_gathering"} <= intents
    assert len(data["by_day"]) == 1 and data["by_day"][0]["turns"] == 2
    assert r2["status"] == "completed"


def test_alerts_fire_on_thresholds(session, thread, monkeypatch):
    s = get_settings()
    assert active_alerts(session) == []  # quiet system

    # a real-model turn that fell back + an error run → fallback & error alerts
    r = service.start_turn(session, thread.id, "STDF가 뭐야?")
    session.query(Message).filter(Message.turn_id == r["turn_id"], Message.role == "assistant").update({"model": "claude-opus-5"})
    session.add(Run(thread_id=thread.id, turn_id=r["turn_id"], step_index=99, kind="llm", name="Agentic analysis fallback",
                    location="HUB", status="success", duration_ms=1.0))
    session.add(Run(thread_id=thread.id, turn_id=r["turn_id"], step_index=100, kind="tool", name="wafermap.render",
                    location="LOCAL", status="error", error="boom", duration_ms=1.0))
    session.commit()
    codes = {a.code for a in active_alerts(session)}
    assert {"llm_fallback_rate", "turn_error_rate"} <= codes

    # latency + token budget
    monkeypatch.setattr(s, "alert_p95_latency_ms", 0.0)
    monkeypatch.setattr(s, "alert_daily_token_budget", 0)
    run = session.query(Run).filter(Run.turn_id == r["turn_id"]).first()
    run.input_tokens = 10
    session.commit()
    codes = {a.code for a in active_alerts(session)}
    assert {"p95_latency", "daily_token_budget"} <= codes

    # weekly satisfaction below threshold (with enough ratings)
    monkeypatch.setattr(s, "alert_min_ratings", 2)
    m = session.query(Message).filter(Message.turn_id == r["turn_id"], Message.role == "assistant").one()
    for _ in range(2):
        session.add(MessageFeedback(message_id=m.id, thread_id=thread.id, rating="down", reason="incorrect"))
    session.commit()
    assert "weekly_satisfaction" in {a.code for a in active_alerts(session)}

    # regression accuracy below threshold
    session.add(EvalRun(week="2026-W35", status="completed", judge_model="h", n_entries=3, accuracy_pct=40.0,
                        finished_at=datetime.utcnow()))
    session.commit()
    alerts = mx.alerts(db=session)
    assert "regression_accuracy" in {a["code"] for a in alerts["alerts"]}
    assert alerts["count"] == len(alerts["alerts"]) >= 5


def test_knowledge_gaps_detect_clarify_low_similarity_and_thumbs_down(session, thread, monkeypatch):
    s = get_settings()
    # clarify turn: no lot for a report request → planner asks back (rule path: 'smart_report' w/o lot → domain_qa;
    # force via a message with intent clarify)
    session.add(Message(thread_id=thread.id, role="user", content="그거 리포트로", turn_id="t-clar"))
    session.add(Message(thread_id=thread.id, role="assistant", content="어느 LOT?", turn_id="t-clar", intent="clarify"))
    session.commit()

    good = service.start_turn(session, thread.id, "E-2003 에러 원인이 뭐고 어떻게 조치해?")
    weird = service.start_turn(session, thread.id, "점심 메뉴 추천해줘 김치찌개 된장찌개")
    good_msg = session.query(Message).filter(Message.turn_id == good["turn_id"], Message.role == "assistant").one()
    fb.create_feedback(good_msg.id, fb.FeedbackBody(rating="down", reason="no_source", comment="출처가 없어요"), db=session)

    monkeypatch.setattr(s, "rag_low_similarity", 0.5)  # make the unrelated question count as low-similarity
    report = ko.gaps(days=7, db=session)
    by_turn = {g["turn_id"]: g for g in report["gaps"]}
    assert "t-clar" in by_turn and by_turn["t-clar"]["reasons"] == ["clarify"]
    assert weird["turn_id"] in by_turn and "low_similarity" in by_turn[weird["turn_id"]]["reasons"]
    assert good["turn_id"] in by_turn and any(r.startswith("thumbs_down:no_source") for r in by_turn[good["turn_id"]]["reasons"])
    assert by_turn[good["turn_id"]]["feedback_comment"] == "출처가 없어요"
    assert report["summary"]["clarify"] == 1 and report["summary"]["thumbs_down"] >= 1


def test_knowledge_gaps_ignore_legacy_artifacts_without_similarity(session, thread):
    """Artifacts written before `similarity` was persisted must not be flagged
    as low-similarity gaps (they'd all read as 0)."""
    import json
    from backend.app.core.db import Artifact
    r = service.start_turn(session, thread.id, "E-2003 에러 원인이 뭐고 어떻게 조치해?")
    run = session.query(Run).filter(Run.turn_id == r["turn_id"], Run.name == "knowledge.search").one()
    art = session.query(Artifact).filter(Artifact.run_id == run.id).one()
    legacy = [{k: v for k, v in p.items() if k != "similarity"} for p in json.loads(art.preview_json)]
    art.preview_json = json.dumps(legacy, ensure_ascii=False)
    session.commit()
    report = ko.gaps(days=7, db=session)
    assert all(g["turn_id"] != r["turn_id"] for g in report["gaps"])


def test_docs_health_reports_retrievals_flags_and_metadata(session, thread):
    r = service.start_turn(session, thread.id, "E-2003 에러 원인이 뭐고 어떻게 조치해?")
    answer = session.query(Message).filter(Message.turn_id == r["turn_id"], Message.role == "assistant").one()
    fb.create_feedback(answer.id, fb.FeedbackBody(rating="down", reason="incorrect"), db=session)  # 👎 co-occurrence path
    report = ko.docs(days=7, db=session)
    docs = {d["source"]: d for d in report["docs"]}
    assert report["doc_count"] >= 30
    e2003 = docs["system_errors/E-2003_Site_Contact_Check_Failure.md"]
    assert e2003["retrievals"] >= 1 and e2003["last_retrieved_at"] is not None
    assert e2003["down_turns"] == 1
    assert "unused" not in e2003["flags"]
    bin_spec = docs["bin_definitions/bin_spec_v3.md"]
    assert bin_spec["owner"] == "Test Engineering Team" and bin_spec["revised_at"] == "2026-06-15"
    assert any("unused" in d["flags"] for d in report["docs"])  # most docs weren't retrieved in this tiny window
    assert report["flag_counts"]["unused"] >= 1
