"""Planner: rule layer (offline) + LLM structured-output layer (scripted) +
conversation memory + clarification."""

from __future__ import annotations

import pytest

from backend.app.core.db import Run
from backend.app.orchestrator import nodes, planner, service
from backend.app.orchestrator.planner import PlanDecision, known_lot_ids, plan, rule_plan


def test_known_lot_ids_come_from_yield_db():
    ids = known_lot_ids()
    assert set(ids) == {"ABC123", "LOT-9F21", "LOT-9F22", "LOT-8C03", "LOT-8C04", "LOT-7A55"}


@pytest.mark.parametrize("message, intent, lots", [
    ("LOT ABC123 7월 수율 왜 떨어졌어?", "yield_analysis", ["ABC123"]),
    ("LOT ABC123 리포트 만들어줘", "smart_report", ["ABC123"]),
    ("LOT ABC123 데이터 수집해줘", "data_gathering", ["ABC123"]),
    ("LOT ABC123 vs LOT LOT-9F21 비교해줘", "lot_comparison", ["ABC123", "LOT-9F21"]),
    ("temp_analysis 임시 데이터 삭제해줘", "db_action", []),
    ("STDF가 뭐야?", "domain_qa", []),
])
def test_rule_plan_classification(message, intent, lots):
    d = rule_plan(message)
    assert d.intent == intent and d.lot_ids == lots


def test_rule_plan_extracts_chip_and_date_range():
    assert rule_plan("chip ABC123_W01_D0_0 불량 분석하고 리포트 만들어줘").intent == "chip_analysis"
    d = rule_plan("2026-07-01 ~ 2026-07-20 기간 LOT 목록 수집해줘")
    assert d.intent == "data_gathering" and (d.date_from, d.date_to) == ("2026-07-01", "2026-07-20")


class ScriptedPlannerLLM:
    """Has `parse` (so the planner uses it) but no `create_message`."""

    def __init__(self, decision: PlanDecision):
        self.decision = decision
        self.calls: list[dict] = []
        self.last_tokens_used = 80

    def parse(self, *, system, user, output_format, max_tokens=2000):
        self.calls.append({"system": system, "user": user})
        assert output_format is PlanDecision
        return self.decision


def test_llm_plan_receives_hint_known_lots_and_filters_unknown_lot_ids():
    llm = ScriptedPlannerLLM(PlanDecision(intent="yield_analysis", lot_ids=["ABC123", "GHOST-1"], rationale="x"))
    d = plan("ABC123 이거 왜 이래?", "", llm)
    assert d.intent == "yield_analysis" and d.lot_ids == ["ABC123"]
    sent = llm.calls[0]["user"]
    assert "알려진 LOT 목록" in sent and "ABC123" in sent and "규칙 기반 1차 판단" in sent


def test_llm_plan_missing_required_lot_becomes_clarification():
    llm = ScriptedPlannerLLM(PlanDecision(intent="smart_report", lot_ids=[], rationale="no lot mentioned"))
    d = plan("리포트 하나 뽑아줘", "", llm)
    assert d.intent == "clarify" and "LOT" in (d.clarification or "")


def test_llm_plan_failure_falls_back_to_rules():
    class Broken:
        def parse(self, **kwargs):
            raise RuntimeError("boom")

    d = plan("LOT ABC123 리포트 만들어줘", "", Broken())
    assert d.intent == "smart_report" and "rule fallback" in d.rationale


def test_clarify_intent_ends_turn_with_question_and_history_reaches_planner(session, thread, monkeypatch):
    service.start_turn(session, thread.id, "STDF가 뭐야?")  # earlier turn → becomes history (FakeLLM path)

    llm = ScriptedPlannerLLM(PlanDecision(intent="clarify", clarification="어느 LOT의 리포트를 만들까요?", rationale="lot missing"))
    monkeypatch.setattr(nodes, "get_llm_client", lambda: llm)
    result = service.start_turn(session, thread.id, "그거 리포트로 만들어줘")

    assert result["status"] == "completed"
    assert result["answer"] == "어느 LOT의 리포트를 만들까요?"
    assert "STDF가 뭐야?" in llm.calls[0]["user"]  # previous turn was passed as conversation memory
    run_names = [r.name for r in session.query(Run).filter(Run.turn_id == result["turn_id"]).all()]
    assert run_names == ["Planner (LangGraph)"]  # nothing else ran


def test_planner_uses_history_placeholder_when_thread_is_new(session, thread, monkeypatch):
    llm = ScriptedPlannerLLM(PlanDecision(intent="domain_qa", rationale="knowledge question"))
    monkeypatch.setattr(nodes, "get_llm_client", lambda: llm)
    monkeypatch.setattr(planner, "known_lot_ids", lambda: ["ABC123"])
    service.start_turn(session, thread.id, "Bin 7이 뭐야?")
    assert "(없음)" in llm.calls[0]["user"]
