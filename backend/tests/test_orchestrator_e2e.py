"""End-to-end pipeline tests for the design doc's section 9 scenario
("LOT ABC123 수율이 왜 떨어졌는지 분석해줘") plus the domain-QA and HITL
db-delete flows. Uses FakeLLMClient (no ANTHROPIC_API_KEY needed)."""

from backend.app.core.db import Artifact, Run
from backend.app.orchestrator import service


def test_yield_analysis_scenario_runs_full_pipeline(session, thread):
    result = service.start_turn(session, thread.id, "LOT ABC123 7월 수율 왜 떨어졌어?")
    assert result["status"] == "completed"
    assert result["answer"]

    runs = session.query(Run).filter(Run.thread_id == thread.id, Run.turn_id == result["turn_id"]).order_by(Run.step_index).all()
    run_names = [r.name for r in runs]
    for expected in ("Planner (LangGraph)", "stdf.parse", "bin-pareto", "wafermap-analysis",
                      "knowledge.search", "site-correlation", "ontology.lookup",
                      "similar-failure-analysis", "LLM 종합 해석"):
        assert expected in run_names, f"missing expected step: {expected}"
    assert all(r.status == "success" for r in runs)


def test_chip_id_triggers_full_analysis_and_report_flow(session, thread):
    """req 5: chip id 하나만 던지면 수집(stdf.find_chip) -> 분석(yield-analysis
    스킬 체인) -> 리포트(report.export)까지 자동으로 이어져야 한다."""
    result = service.start_turn(session, thread.id, "chip ABC123_W01_D0_0 불량 분석하고 리포트 만들어줘")
    assert result["status"] == "completed"
    assert "ABC123_W01_D0_0" in result["answer"]
    assert "ABC123" in result["answer"]

    runs = session.query(Run).filter(Run.thread_id == thread.id, Run.turn_id == result["turn_id"]).order_by(Run.step_index).all()
    run_names = [r.name for r in runs]
    for expected in ("Planner (LangGraph)", "stdf.find_chip", "stdf.parse", "tester-correlation", "report.export"):
        assert expected in run_names, f"missing expected step: {expected}"
    assert all(r.status == "success" for r in runs)

    artifacts = session.query(Artifact).filter(Artifact.thread_id == thread.id).all()
    assert any(a.name == "ABC123_report.html" for a in artifacts)


def test_data_gathering_by_lot_exports_csv_and_returns_artifacts(session, thread):
    result = service.start_turn(session, thread.id, "LOT ABC123 데이터 수집해줘")
    assert result["status"] == "completed"
    assert "수집 완료" in result["answer"]

    run_names = [r.name for r in session.query(Run).filter(Run.turn_id == result["turn_id"]).all()]
    assert "stdf.parse" in run_names and "data.export_table" in run_names
    assert "LLM 종합 해석" not in run_names

    names = [a["name"] for a in result["artifacts"]]
    assert "ABC123_die_data.csv" in names
    csv_artifact = next(a for a in result["artifacts"] if a["name"] == "ABC123_die_data.csv")
    assert csv_artifact["has_file"] and csv_artifact["file_url"]


def test_data_gathering_by_date_range(session, thread):
    result = service.start_turn(session, thread.id, "2026-07-01 ~ 2026-07-20 기간 LOT 목록 수집해줘")
    assert result["status"] == "completed"
    assert "6건" in result["answer"]
    assert any(a["name"] == "lots_by_date_result" for a in result["artifacts"])


def test_lot_comparison_intent(session, thread):
    result = service.start_turn(session, thread.id, "LOT ABC123 vs LOT LOT-9F21 비교해줘")
    assert result["status"] == "completed"
    assert "Bin 7" in result["answer"]
    assert any(a["name"] == "lot_comparison" for a in result["artifacts"])


def test_yield_analysis_result_includes_artifacts(session, thread):
    result = service.start_turn(session, thread.id, "LOT ABC123 7월 수율 왜 떨어졌어?")
    assert len(result["artifacts"]) > 5
    assert any(a["kind"] == "Image" for a in result["artifacts"])


def test_domain_qa_scenario(session, thread):
    result = service.start_turn(session, thread.id, "STDF가 뭐야?")
    assert result["status"] == "completed"
    runs = session.query(Run).filter(Run.thread_id == thread.id, Run.turn_id == result["turn_id"]).all()
    assert any(r.name == "knowledge.search" for r in runs)


def test_hitl_db_delete_requires_approval_then_executes_on_approve(session, thread):
    pending = service.start_turn(session, thread.id, "temp_analysis 임시 데이터 삭제해줘")
    assert pending["status"] == "awaiting_approval"
    assert pending["payload"]["tool"] == "db.delete"
    assert pending["payload"]["risk_level"] == "High"

    resumed = service.resume_turn(session, thread.id, pending["approval_id"], True)
    assert resumed["status"] == "completed"
    assert "승인" in resumed["answer"]


def test_hitl_pending_approval_survives_graph_rebuild(session, thread):
    """Checkpoints are in SQLite now — a pending interrupt must resume after
    the process (here: the compiled graph singleton) is recreated."""
    from backend.app.orchestrator import graph as graph_module

    pending = service.start_turn(session, thread.id, "temp_analysis 임시 데이터 삭제해줘")
    assert pending["status"] == "awaiting_approval"

    graph_module._graph = None  # simulate server restart
    resumed = service.resume_turn(session, thread.id, pending["approval_id"], True)
    assert resumed["status"] == "completed"
    assert "승인" in resumed["answer"]


def test_hitl_db_delete_rejected_does_not_execute(session, thread):
    pending = service.start_turn(session, thread.id, "temp_analysis 임시 데이터 삭제해줘")
    resumed = service.resume_turn(session, thread.id, pending["approval_id"], False)
    assert resumed["status"] == "completed"
    assert "거부" in resumed["answer"]
