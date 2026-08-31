"""Fail Chip Analysis actually analyses the chip: chip-inspection skill,
toolbox seed context, inspect_chip action, report Chip Summary section."""

from types import SimpleNamespace

import pytest

from backend.app.core.db import Artifact, Run
from backend.app.orchestrator import nodes, service
from backend.app.skills import chip_inspection
from backend.app.tools.base import ToolContext
from backend.app.tools.executor import execute_tool


def _ctx(session, thread):
    return ToolContext(session=session, thread_id=thread.id, turn_id="t", step_index=1, agent="test")


def _failing_chip(die_df) -> str:
    edge = die_df[(die_df["hard_bin"] == 7) & (die_df["site"].isin([3, 4]))]
    return str(edge.iloc[0]["chip_id"])


def test_chip_inspection_skill_on_pass_and_fail_dies(session, thread):
    die_df = execute_tool(_ctx(session, thread), "stdf.parse", lot_id="ABC123").data

    ok = chip_inspection.compute(die_df, "ABC123_W01_D0_0")
    assert ok.data["is_pass"] and ok.data["hard_bin"] == 1
    assert ok.data["out_of_spec"] == []
    assert ok.data["neighbor_count"] > 0 and ok.data["edge_radius_frac"] == 0.0
    assert set(ok.data["measurements"]["status"]) <= {"ok", "marginal", "above_hi", "below_lo"}

    bad_id = _failing_chip(die_df)
    bad = chip_inspection.compute(die_df, bad_id)
    assert not bad.data["is_pass"] and bad.data["hard_bin"] == 7
    assert "VTH_P1" in bad.data["out_of_spec"]  # Bin 7's signature test is out of spec on that die
    assert bad.data["is_edge"]
    assert "out-of-spec 1" in bad.summary or "out-of-spec" in bad.summary

    with pytest.raises(ValueError):
        chip_inspection.compute(die_df, "ABC123_W99_D0_0")


def test_chip_outlier_scatter_tool_marks_target_and_reports_z(session, thread):
    die_df = execute_tool(_ctx(session, thread), "stdf.parse", lot_id="ABC123").data
    bad_id = _failing_chip(die_df)
    result = execute_tool(_ctx(session, thread), "chart.chip_scatter", die_df=die_df, chip_id=bad_id, test_name="VTH_P1")
    assert result.artifact_id and result.data["path"].endswith(f"{bad_id}_VTH_P1.png")
    assert abs(result.data["z_vs_lot"]) >= 2.0  # a Bin-7 die is a VTH_P1 outlier vs the lot
    with pytest.raises(ValueError):
        execute_tool(_ctx(session, thread), "chart.chip_scatter", die_df=die_df, chip_id=bad_id, test_name="NOPE")


def test_chip_inspection_lists_outlier_items_for_scatter(session, thread):
    die_df = execute_tool(_ctx(session, thread), "stdf.parse", lot_id="ABC123").data
    bad = chip_inspection.compute(die_df, _failing_chip(die_df))
    assert bad.data["outlier_items"] and bad.data["outlier_items"][0] == "VTH_P1"
    assert len(bad.data["outlier_items"]) <= 3


def test_fixed_pipeline_chip_analysis_reports_chip_evidence(session, thread):
    die_df = execute_tool(_ctx(session, thread), "stdf.parse", lot_id="ABC123").data
    bad_id = _failing_chip(die_df)

    result = service.start_turn(session, thread.id, f"chip {bad_id} 불량 분석하고 리포트 만들어줘")
    assert result["status"] == "completed"
    first_line = result["answer"].splitlines()[0]
    assert first_line.startswith(f"[Chip {bad_id}] FAIL — Bin 7")
    assert "spec 이탈 항목: VTH_P1" in first_line

    names = [r.name for r in session.query(Run).filter(Run.turn_id == result["turn_id"]).all()]
    assert "chip-inspection" in names and "chart.chip_scatter" in names
    arts = session.query(Artifact).filter(Artifact.thread_id == thread.id).all()
    assert any(a.name == f"chip_inspection_{bad_id}" for a in arts)
    assert any(a.name == f"chip_scatter_{bad_id}_VTH_P1.png" and a.kind == "Image" for a in arts)
    report = next(a for a in arts if a.name == "ABC123_report.html")
    html = open(report.path, encoding="utf-8").read()
    assert "Chip Summary" in html and "Chip Outlier" in html and "VTH_P1" in html


def _text(t):
    return SimpleNamespace(type="text", text=t)


def _tool(name, input, id_):
    return SimpleNamespace(type="tool_use", name=name, input=input, id=id_)


def _resp(*blocks):
    return SimpleNamespace(content=list(blocks), stop_reason="tool_use", usage=SimpleNamespace(input_tokens=1, output_tokens=1))


def test_agentic_chip_analysis_seeds_target_chip_and_supports_inspect_neighbor(session, thread, monkeypatch):
    die_df = execute_tool(_ctx(session, thread), "stdf.parse", lot_id="ABC123").data
    bad_id = _failing_chip(die_df)
    row = die_df[die_df["chip_id"] == bad_id].iloc[0]
    neighbor_id = f"ABC123_{row['wafer_id'].split('_')[1]}_D{int(row['die_x']) + 1}_{int(row['die_y'])}"

    class Scripted:
        last_tokens_used = 0

        def __init__(self):
            self.calls = []
            self.script = [
                _resp(_text("target chip이 VTH_P1 spec 이탈 → 이웃 die와 site 편중 확인"),
                      _tool("inspect_chip", {"chip_id": neighbor_id}, "tu1"),
                      _tool("site_correlation", {"focus_bin_no": 7}, "tu2")),
                _resp(_tool("finish_analysis", {
                    "conclusion": f"chip {bad_id}는 VTH_P1 상한 이탈로 Bin 7 판정 — site 3/4 edge-ring 패턴의 일부입니다.",
                    "root_cause_hypotheses": [], "recommended_actions": ["probe card 점검"], "confidence": "high"}, "tu3")),
            ]

        def create_message(self, *, system, messages, tools=None, max_tokens=4096):
            self.calls.append({"system": system, "messages": list(messages), "tools": tools})
            return self.script.pop(0)

    llm = Scripted()
    monkeypatch.setattr(nodes, "get_llm_client", lambda: llm)
    result = service.start_turn(session, thread.id, f"chip {bad_id} 불량 분석하고 리포트 만들어줘")
    assert result["status"] == "completed"

    seed = llm.calls[0]["messages"][0]["content"]
    assert "target_chip" in seed and bad_id in seed and '"out_of_spec": ["VTH_P1"' in seed
    assert '"scatter"' in seed and "chip outlier scatter" in seed  # target's scatter already rendered in the seed
    assert "target_chip" in llm.calls[0]["system"]
    assert any(t["name"] == "inspect_chip" for t in llm.calls[0]["tools"])

    fed_back = {b["tool_use_id"]: b for b in llm.calls[1]["messages"][-1]["content"]}
    assert fed_back["tu1"]["is_error"] is False and neighbor_id in fed_back["tu1"]["content"]

    assert result["answer"].startswith(f"[Chip {bad_id}] FAIL — Bin 7")
    assert "VTH_P1 상한 이탈" in result["answer"]
    names = [r.name for r in session.query(Run).filter(Run.turn_id == result["turn_id"]).all()]
    assert names.count("chip-inspection") == 2  # seed (target) + neighbor via action
