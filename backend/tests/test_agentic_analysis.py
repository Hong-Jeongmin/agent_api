"""Exercises the agentic analysis loop with a scripted stand-in for the
Anthropic client: the script decides which tools to call at each step (as the
real model would), while every tool/skill underneath runs for real against the
simulation data. Verifies (1) the loop executes exactly the chosen tools and
nothing else, (2) each planning step is recorded as an llm Run, (3) tool
errors are fed back as is_error rather than crashing, (4) the structured
finish_analysis result drives the final answer, and (5) an API failure falls
back to the fixed pipeline."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from backend.app.core.db import AnalysisCase, Run
from backend.app.orchestrator import nodes, service


def _text(t):
    return SimpleNamespace(type="text", text=t)


def _tool(name, input, id_):
    return SimpleNamespace(type="tool_use", name=name, input=input, id=id_)


def _resp(*blocks, stop_reason="tool_use"):
    return SimpleNamespace(content=list(blocks), stop_reason=stop_reason,
                           usage=SimpleNamespace(input_tokens=100, output_tokens=50))


class ScriptedLLM:
    """Not a FakeLLMClient → nodes take the agentic path. Returns pre-scripted
    tool_use responses in order and records what it was sent."""

    def __init__(self, script):
        self.script = list(script)
        self.calls: list[dict] = []
        self.last_tokens_used = 150

    def create_message(self, *, system, messages, tools=None, max_tokens=4096):
        # snapshot — the loop keeps appending to the same list after this call
        self.calls.append({"system": system, "messages": list(messages), "tools": tools})
        if not self.script:
            raise AssertionError("script exhausted")
        return self.script.pop(0)

    def complete(self, system, user):  # smart_report / synth never call this on the agentic path
        raise AssertionError("complete() should not be used when agentic findings exist")


FINISH = _tool("finish_analysis", {
    "conclusion": "Bin 7 edge-ring 불량이 site 3/4 및 VTH_P1 이탈과 함께 나타나 probe card 마모가 유력합니다.",
    "root_cause_hypotheses": [{"hypothesis": "Probe card 니들 마모", "evidence": "site 3/4 편중 + edge-ring", "confidence": "high"}],
    "recommended_actions": ["Probe card 교체 후 재측정", "Contact resistance 트렌드 확인"],
    "confidence": "high",
}, "tu_finish")


@pytest.fixture()
def scripted(monkeypatch):
    def install(script):
        llm = ScriptedLLM(script)
        monkeypatch.setattr(nodes, "get_llm_client", lambda: llm)
        return llm
    return install


def test_agentic_loop_runs_only_chosen_tools_and_records_planner_steps(session, thread, scripted):
    llm = scripted([
        _resp(_text("최다 불량이 Bin 7이므로 공간 분포와 site 편중을 먼저 본다."),
              _tool("wafer_spatial_stats", {}, "tu1"),
              _tool("site_correlation", {"focus_bin_no": 7}, "tu2")),
        _resp(_tool("render_wafer_map", {"wafer_id": "ABC123_W20"}, "tu3"),
              _tool("similar_failure_analysis", {"test_name": "VTH_P1", "bin_no": 7}, "tu4")),
        _resp(FINISH),
    ])

    result = service.start_turn(session, thread.id, "LOT ABC123 7월 수율 왜 떨어졌어?")
    assert result["status"] == "completed"
    assert "probe card 마모" in result["answer"]
    assert "원인 가설" in result["answer"] and "권고 조치" in result["answer"]

    runs = session.query(Run).filter(Run.turn_id == result["turn_id"]).order_by(Run.step_index).all()
    names = [r.name for r in runs]
    assert names.count("Analysis Planner · step 1") == 1
    assert "Analysis Planner · step 3" in names
    assert all(r.status == "success" for r in runs)
    # seed step always runs; chosen tools ran; un-chosen analyses did NOT run
    for expected in ("yield-analysis", "bin-pareto", "wafermap-analysis", "site-correlation",
                     "wafermap.render", "pattern.classify", "ontology.lookup", "similar-failure-analysis"):
        assert expected in names, expected
    for not_expected in ("parametric-analysis", "tester-correlation", "trend-analysis", "chart.scatter", "LLM 종합 해석"):
        assert not_expected not in names, not_expected

    # the model saw the seed overview first, then tool results
    first_user = llm.calls[0]["messages"][0]["content"]
    assert "기본 현황" in first_user and "ABC123" in first_user
    second_call_msgs = llm.calls[1]["messages"]
    assert second_call_msgs[-1]["role"] == "user"
    assert all(block["type"] == "tool_result" and not block.get("is_error") for block in second_call_msgs[-1]["content"])

    case = session.query(AnalysisCase).filter(AnalysisCase.lot_id == "ABC123").one()
    assert case.top_bin_no == 7 and case.pattern in {"edge-ring", "edge", "site-cluster", "random"}
    assert "probe card" in case.root_cause_summary
    assert any(a["kind"] == "Image" for a in result["artifacts"])


def test_agentic_loop_feeds_tool_errors_back_and_still_finishes(session, thread, scripted):
    llm = scripted([
        _resp(_tool("render_wafer_map", {"wafer_id": "NOPE_W99"}, "tu1"),
              _tool("compare_with_lot", {"other_lot_id": "LOT-9F21"}, "tu2")),
        _resp(FINISH),
    ])
    result = service.start_turn(session, thread.id, "LOT ABC123 수율 분석해줘")
    assert result["status"] == "completed"

    fed_back = llm.calls[1]["messages"][-1]["content"]
    by_id = {b["tool_use_id"]: b for b in fed_back}
    assert by_id["tu1"]["is_error"] is True and "No die data" in by_id["tu1"]["content"]
    assert by_id["tu2"]["is_error"] is False and "delta" in by_id["tu2"]["content"]
    # the failing wafermap.render is recorded as an error Run, not swallowed silently
    runs = session.query(Run).filter(Run.turn_id == result["turn_id"]).all()
    assert any(r.name == "wafermap.render" and r.status == "error" for r in runs)


def test_agentic_loop_step_budget_forces_conclusion(session, thread, scripted, monkeypatch):
    monkeypatch.setattr(nodes.get_settings(), "agent_max_steps", 2)
    llm = scripted([
        _resp(_tool("parametric_cpk", {}, "tu1")),
        _resp(_text("근거가 부족하지만 Cpk 이탈 항목이 관찰됨"), stop_reason="end_turn"),
    ])
    result = service.start_turn(session, thread.id, "LOT ABC123 수율 분석해줘")
    assert result["status"] == "completed"
    assert "Cpk 이탈" in result["answer"]
    # the budget message was injected before the final call
    assert "예산이 소진" in llm.calls[1]["messages"][-1]["content"]


def test_agentic_failure_falls_back_to_fixed_pipeline(session, thread, monkeypatch):
    class BrokenLLM:
        last_tokens_used = 0

        def create_message(self, **kwargs):
            raise ConnectionError("simulated API outage")

        def complete(self, system, user):
            raise ConnectionError("simulated API outage")

    monkeypatch.setattr(nodes, "get_llm_client", lambda: BrokenLLM())
    result = service.start_turn(session, thread.id, "LOT ABC123 수율 분석해줘")
    assert result["status"] == "completed"
    assert "수율 현황" in result["answer"]  # deterministic offline summary was used for the answer too
    names = [r.name for r in session.query(Run).filter(Run.turn_id == result["turn_id"]).all()]
    assert "Agentic analysis fallback" in names
    assert "parametric-analysis" in names and "site-correlation" in names  # fixed pipeline ran


def test_smart_report_uses_agentic_conclusion(session, thread, scripted):
    scripted([_resp(_tool("site_correlation", {"focus_bin_no": 7}, "tu1")), _resp(FINISH)])
    result = service.start_turn(session, thread.id, "LOT ABC123 리포트 만들어줘")
    assert result["status"] == "completed"
    assert "probe card 마모" in result["answer"]
    assert any(a["name"] == "ABC123_report.html" for a in result["artifacts"])


def test_mcp_tool_is_discovered_called_and_recorded_in_existing_agent_loop(session, thread, scripted):
    mcp_tool = "mcp_wati_demo_calculate_yield_delta"
    llm = scripted([
        _resp(_tool(mcp_tool, {"actual_yield_pct": 94.0, "target_yield_pct": 95.0}, "tu_mcp")),
        _resp(FINISH),
    ])

    result = service.start_turn(session, thread.id, "LOT ABC123 수율 분석해줘")

    assert result["status"] == "completed"
    exposed = {tool["name"] for tool in llm.calls[0]["tools"]}
    assert mcp_tool in exposed
    tool_result = llm.calls[1]["messages"][-1]["content"][0]
    assert tool_result["tool_use_id"] == "tu_mcp"
    assert tool_result["is_error"] is False
    assert '"status": "below_target"' in tool_result["content"]

    run = session.query(Run).filter(Run.turn_id == result["turn_id"], Run.name == mcp_tool).one()
    assert run.location == "LOCAL" and run.status == "success"
    assert "94.0" not in run.input_json and "95.0" not in run.input_json
    assert run.output_summary == "MCP tool completed"
