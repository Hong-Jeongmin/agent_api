"""Regression evaluation over the golden dataset (offline: heuristic judge)."""

from backend.app.api import routes_evaluation as ev_api
from backend.app.api import routes_metrics as mx
from backend.app.core.db import EvalResult, EvalRun, GoldenDatasetEntry, Message, Thread
from backend.app.orchestrator import service
from backend.app.quality.evaluation import _sources_match, run_evaluation


def _golden(session, thread, question, answer, expected="", status="approved"):
    e = GoldenDatasetEntry(source_message_id="m", thread_id=thread.id, user_question=question, bad_answer="x",
                           corrected_answer=answer, expected_sources=expected, status=status, reviewer="expert")
    session.add(e)
    session.commit()
    return e


def test_sources_match_is_filename_based_and_tolerant():
    assert _sources_match(["system_errors/E-2003_Site_Contact_Check_Failure.md"], ["system_errors/E-2003_Site_Contact_Check_Failure.md"])
    assert _sources_match(["E-2003_Site_Contact_Check_Failure"], ["system_errors\\E-2003_Site_Contact_Check_Failure.md"])
    assert not _sources_match([], ["a.md"])
    assert not _sources_match(["a.md"], ["b.md"])


def test_run_evaluation_scores_entries_and_bypasses_verified_cache(session, thread):
    _golden(session, thread, "E-2003 에러 원인이 뭐고 어떻게 조치해?",
            "E-2003 Site Contact Check Failure: probe card 니들 마모/오염, chuck Z-height 이탈, 니들 파손. 조치: cleaning → Z-height 재보정 → probe card 점검/교체.",
            expected="system_errors/E-2003_Site_Contact_Check_Failure.md")
    _golden(session, thread, "probe card 교체 주기가 얼마야?",
            "표준 교체 주기는 100,000 touchdown 또는 3개월 중 먼저 도래하는 시점.",
            expected="equipment_manuals/TESTER-01_manual.md")
    _golden(session, thread, "draft는 평가 대상이 아니다", "x", status="draft")

    summary = run_evaluation(session)
    assert summary.n_entries == 2 and summary.judge_model == "heuristic-tfidf"
    assert summary.accuracy_pct is not None and 0 <= summary.accuracy_pct <= 100
    assert summary.retrieval_hit_rate_pct == 100.0  # both expected docs are retrieved for their questions

    run = session.get(EvalRun, summary.run_id)
    assert run.status == "completed" and run.finished_at is not None
    results = session.query(EvalResult).filter(EvalResult.run_id == run.id).all()
    assert len(results) == 2 and all(r.error == "" for r in results)
    # eval_mode: the bot did NOT just echo the verified answer back
    assert all("도메인 전문가 검증 답변" not in r.bot_answer for r in results)
    assert all(r.intent == "domain_qa" for r in results)

    eval_thread = session.query(Thread).filter(Thread.kind == "eval").one()
    assert eval_thread.id == results[0].thread_id


def test_eval_traffic_is_excluded_from_user_metrics_but_accuracy_is_shown(session, thread):
    _golden(session, thread, "STDF가 뭐야?", "Standard Test Data Format — 테스터가 생성하는 표준 결과 파일.", expected="glossary.md")
    run_evaluation(session)
    # a real user answer this week, none rated
    session.add(Message(thread_id=thread.id, role="assistant", content="a", intent="domain_qa"))
    session.commit()

    data = mx.weekly_metrics(weeks=2, db=session)
    wk = data["weeks"][-1]
    assert wk["answers"] == 1  # the eval thread's answers are not counted
    assert wk["eval"] is not None and wk["eval"]["n_entries"] == 1
    assert wk["eval"]["accuracy_pct"] is not None


def test_evaluation_api_lists_runs_with_results(session, thread):
    _golden(session, thread, "Bin 7이 뭐야?", "Param High Edge — Vth 상한 초과, edge/site 편중 시 probe card 마모 의심.", expected="bin_definitions/bin_spec_v3.md")
    started = ev_api.start_run(ev_api.RunBody(max_entries=5), db=session)
    assert started["status"] == "completed" and started["n_entries"] == 1
    runs = ev_api.list_runs(db=session)
    assert runs[0]["id"] == started["id"]
    detail = ev_api.get_run(started["id"], db=session)
    assert len(detail["results"]) == 1
    r = detail["results"][0]
    assert r["question"] == "Bin 7이 뭐야?" and r["factual_score"] in (0, 1, 2)
    assert isinstance(r["retrieved_sources"], list)


def test_run_with_no_approved_entries_completes_empty(session, thread):
    s = run_evaluation(session)
    assert s.n_entries == 0 and s.accuracy_pct is None
    assert session.get(EvalRun, s.run_id).status == "completed"


def test_eval_mode_hides_golden_wiki_docs_from_retrieval(session, thread, tmp_path, monkeypatch):
    """The answer sheet must not be retrievable while being graded: apply a
    golden entry (writes golden/*.md into the wiki), then confirm an eval-mode
    turn never retrieves anything under golden/ while a normal turn can."""
    from backend.app.api import routes_feedback as fb
    from backend.app.core.config import get_settings
    from backend.app.core.provenance import retrieved_knowledge

    settings = get_settings()
    wiki = tmp_path / "wiki"
    wiki.mkdir()
    (wiki / "glossary.md").write_text("# 용어집\n\n| 용어 | 설명 |\n|---|---|\n| STDF | 표준 테스트 데이터 포맷 |\n", encoding="utf-8")
    monkeypatch.setattr(settings, "knowledge_wiki_dir", wiki)
    monkeypatch.setattr(settings, "rag_index_dir", tmp_path / "rag")

    session.add(Message(thread_id=thread.id, role="user", content="Touchdown이 뭐야?"))
    session.commit()
    bad = Message(thread_id=thread.id, role="assistant", content="모릅니다")
    session.add(bad)
    session.commit()
    entry = fb.create_golden_entry(fb.GoldenDatasetBody(source_message_id=bad.id), db=session)
    fb.update_golden_entry(entry["id"], fb.GoldenUpdateBody(corrected_answer="Touchdown은 probe card가 wafer에 접촉한 횟수로 마모도 지표다.", reviewer="e"), db=session)
    fb.approve_golden_entry(entry["id"], db=session)
    fb.apply_golden_entry(entry["id"], db=session)

    normal = service.start_turn(session, thread.id, "Touchdown 이라는 용어 설명해줘 마모도 지표 접촉 횟수")
    graded = service.start_turn(session, thread.id, "Touchdown 이라는 용어 설명해줘 마모도 지표 접촉 횟수", eval_mode=True)
    normal_sources = [r["source"] for r in retrieved_knowledge(session, normal["turn_id"])]
    graded_sources = [r["source"] for r in retrieved_knowledge(session, graded["turn_id"])]
    assert any(s.startswith("golden/") for s in normal_sources) or "검증 답변" in normal["answer"]
    assert graded_sources and not any(s.startswith("golden/") for s in graded_sources)


def test_eval_mode_flag_skips_golden_lookup(session, thread):
    _golden(session, thread, "STDF가 뭐야?", "검증된 STDF 설명")
    served = service.start_turn(session, thread.id, "STDF가 뭐야?")
    assert "도메인 전문가 검증 답변" in served["answer"]
    generated = service.start_turn(session, thread.id, "STDF가 뭐야?", eval_mode=True)
    assert "도메인 전문가 검증 답변" not in generated["answer"]
