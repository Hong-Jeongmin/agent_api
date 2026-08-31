"""Feedback → review queue → golden dataset → back into the bot."""

import pytest
from fastapi import HTTPException

from backend.app.api import routes_feedback as fb
from backend.app.core.db import GoldenDatasetEntry, Message
from backend.app.orchestrator import service
from backend.app.rag import vector_store as vs_module


def _make_messages(session, thread):
    user_msg = Message(thread_id=thread.id, role="user", content="LOT ABC123 수율 왜 떨어졌어?")
    session.add(user_msg)
    session.commit()
    assistant_msg = Message(thread_id=thread.id, role="assistant", content="원인을 알 수 없습니다.")
    session.add(assistant_msg)
    session.commit()
    return user_msg, assistant_msg


def test_create_feedback_up_and_down(session, thread):
    _, assistant_msg = _make_messages(session, thread)
    result = fb.create_feedback(assistant_msg.id, fb.FeedbackBody(rating="down", reason="incorrect", comment="틀린 답변"), db=session)
    assert result["rating"] == "down" and result["reason"] == "incorrect"
    assert result["thread_id"] == thread.id
    assert len(fb.list_thread_feedback(thread.id, db=session)) == 1


def test_create_feedback_rejects_invalid_rating_or_reason(session, thread):
    _, assistant_msg = _make_messages(session, thread)
    with pytest.raises(ValueError):
        fb.create_feedback(assistant_msg.id, fb.FeedbackBody(rating="meh"), db=session)
    with pytest.raises(ValueError):
        fb.create_feedback(assistant_msg.id, fb.FeedbackBody(rating="down", reason="whatever"), db=session)


def test_create_feedback_404_for_unknown_message(session, thread):
    with pytest.raises(HTTPException):
        fb.create_feedback("does-not-exist", fb.FeedbackBody(rating="up"), db=session)


def test_thumbs_down_creates_one_review_draft_with_what_the_bot_saw(session, thread):
    """A real domain-QA turn, then 👎: the draft must carry the retrieved
    knowledge chunks (provenance) so the reviewer sees what the bot saw."""
    result = service.start_turn(session, thread.id, "E-2003 에러 원인이 뭐야?")
    answer = session.query(Message).filter(Message.thread_id == thread.id, Message.role == "assistant").one()
    assert answer.turn_id == result["turn_id"] and answer.intent == "domain_qa"

    first = fb.create_feedback(answer.id, fb.FeedbackBody(rating="down", reason="incomplete"), db=session)
    second = fb.create_feedback(answer.id, fb.FeedbackBody(rating="down", reason="incorrect"), db=session)
    assert first["golden_entry_id"] == second["golden_entry_id"]  # queued once, not per click

    entry = fb.get_golden_entry(first["golden_entry_id"], db=session)
    assert entry["status"] == "draft"
    assert entry["user_question"] == "E-2003 에러 원인이 뭐야?"
    assert entry["feedback_reason"] == "incomplete"
    assert any("E-2003" in s["source"] for s in entry["retrieved_sources"])

    prov = fb.get_provenance(answer.id, db=session)
    assert "knowledge.search" in prov["tool_names"] and prov["retrieved_knowledge"]


def test_golden_dataset_autofills_question_and_answer(session, thread):
    user_msg, assistant_msg = _make_messages(session, thread)
    entry = fb.create_golden_entry(
        fb.GoldenDatasetBody(source_message_id=assistant_msg.id,
                              corrected_answer="Bin7 probe card 마모가 원인입니다.", reviewer="qc_eng"),
        db=session,
    )
    assert entry["user_question"] == user_msg.content
    assert entry["bad_answer"] == assistant_msg.content
    assert entry["status"] == "draft"

    approved = fb.approve_golden_entry(entry["id"], db=session)
    assert approved["status"] == "approved"
    assert len(fb.list_golden_entries(status="approved", db=session)) == 1


def test_golden_dataset_rejects_user_message_as_source(session, thread):
    user_msg, _ = _make_messages(session, thread)
    with pytest.raises(ValueError):
        fb.create_golden_entry(fb.GoldenDatasetBody(source_message_id=user_msg.id, corrected_answer="x"), db=session)


def test_golden_update_validates_root_cause_and_approval_needs_answer(session, thread):
    _, assistant_msg = _make_messages(session, thread)
    entry = fb.create_golden_entry(fb.GoldenDatasetBody(source_message_id=assistant_msg.id), db=session)
    with pytest.raises(ValueError):
        fb.approve_golden_entry(entry["id"], db=session)  # empty corrected_answer
    with pytest.raises(ValueError):
        fb.update_golden_entry(entry["id"], fb.GoldenUpdateBody(root_cause="bad_value"), db=session)
    updated = fb.update_golden_entry(entry["id"], fb.GoldenUpdateBody(
        corrected_answer="답", root_cause="retrieval_miss", reviewer="me", expected_sources="bin_definitions/bin_spec_v3.md"), db=session)
    assert updated["root_cause"] == "retrieval_miss" and updated["expected_sources"].endswith("bin_spec_v3.md")


def test_apply_writes_wiki_doc_rebuilds_index_and_bot_serves_verified_answer(session, thread, tmp_path, monkeypatch):
    from backend.app.core.config import get_settings
    settings = get_settings()
    wiki = tmp_path / "wiki"
    wiki.mkdir()
    (wiki / "glossary.md").write_text("# 용어집\n\n| 용어 | 설명 |\n|---|---|\n| STDF | 표준 테스트 데이터 포맷 |\n", encoding="utf-8")
    monkeypatch.setattr(settings, "knowledge_wiki_dir", wiki)
    monkeypatch.setattr(settings, "rag_index_dir", tmp_path / "rag")

    # a knowledge question (no LOT id → domain_qa), so the follow-up goes through golden.lookup
    session.add(Message(thread_id=thread.id, role="user", content="Bin 7이 특정 site에 몰리면 뭘 의심해야 해?"))
    session.commit()
    assistant_msg = Message(thread_id=thread.id, role="assistant", content="모릅니다")
    session.add(assistant_msg)
    session.commit()
    entry = fb.create_golden_entry(fb.GoldenDatasetBody(source_message_id=assistant_msg.id), db=session)
    fb.update_golden_entry(entry["id"], fb.GoldenUpdateBody(
        corrected_answer="Bin 7은 site 3/4 probe card 니들 마모가 1순위 원인입니다.", reviewer="expert",
        root_cause="generation_error", expected_sources="issue_reports/8D_bin7_probe_card_wear_1.md"), db=session)
    fb.approve_golden_entry(entry["id"], db=session)

    applied = fb.apply_golden_entry(entry["id"], db=session)
    assert applied["status"] == "applied" and applied["applied_at"]
    doc = wiki / "golden" / f"golden_{entry['id']}.md"
    assert doc.exists() and "검증 답변" in doc.read_text(encoding="utf-8")
    assert applied["index_chunks"] >= 2  # glossary + golden doc

    # near-duplicate question → verified answer served without regeneration
    result = service.start_turn(session, thread.id, "Bin 7이 특정 site에 몰리면 무엇을 의심해야 하나요?")
    assert "probe card 니들 마모" in result["answer"]
    assert "도메인 전문가 검증 답변 · 검수자: expert" in result["answer"]
    assert "knowledge_search_result" not in [a["name"] for a in result["artifacts"]]  # served, not regenerated


def test_unrelated_question_is_not_served_from_golden_cache(session, thread):
    _, assistant_msg = _make_messages(session, thread)
    e = GoldenDatasetEntry(source_message_id=assistant_msg.id, thread_id=thread.id, user_question="probe card 교체 주기가 얼마야?",
                           bad_answer="x", corrected_answer="100,000 touchdown", status="approved")
    session.add(e)
    session.commit()
    result = service.start_turn(session, thread.id, "STDF가 뭐야?")
    assert "도메인 전문가 검증 답변" not in result["answer"]
