"""ENGR 초안 → 관리자 승인 → 위키 기록 → 챗봇이 검색 가능해지기까지."""

import pytest

from backend.app.api import routes_knowledge as rk
from backend.app.core.config import get_settings
from backend.app.core.db import KnowledgeDraft
from backend.app.knowledge.drafts import render_draft, validate_draft
from backend.app.rag.ingest import build_index
from backend.app.rag.vector_store import VectorStore
from backend.app.wiki.parser import render_frontmatter
from backend.app.wiki.repository import load_wiki


@pytest.fixture()
def wiki_sandbox(tmp_path, monkeypatch):
    """실제 knowledge_wiki를 건드리지 않도록 임시 위키로 격리한다."""
    root = tmp_path / "wiki"
    (root / "test_item_ontology").mkdir(parents=True)
    (root / "test_item_ontology" / "CONT_RES.md").write_text(
        render_frontmatter(title="CONT_RES", type="reference", source_status="official",
                           confidence="high") + "# CONT_RES\n\n접촉저항.\n", encoding="utf-8")
    settings = get_settings()
    monkeypatch.setattr(settings, "knowledge_wiki_dir", root)
    monkeypatch.setattr(settings, "rag_index_dir", tmp_path / "idx")
    from backend.app.rag import vector_store as vs
    monkeypatch.setattr(vs, "_store", None)
    build_index()
    return root


def _body(**over) -> rk.DraftBody:
    base = dict(title="프로브 카드 교체 판단 기준", category="runbooks", doc_type="runbook",
                source_status="verified-operation", confidence="high", author="engr_kim",
                tags="probe-card", sources="사내 표준 TE-014",
                related="test_item_ontology/CONT_RES",
                body="## 판단 기준\nCONT_RES 평균이 기준 대비 +30% 이상이면 점검 대상.")
    base.update(over)
    return rk.DraftBody(**base)


# ------------------------------------------------------------------ 형식


def test_draft_renders_to_a_document_the_wiki_parser_accepts(wiki_sandbox):
    draft = KnowledgeDraft(id="d1", **_body().model_dump())
    v = validate_draft(draft)
    assert v.publishable and v.slug == "runbooks/프로브-카드-교체-판단-기준"
    assert v.markdown.startswith("---\n") and "confidence: high" in v.markdown
    assert "- [[test_item_ontology/CONT_RES]]" in v.markdown


def test_validation_uses_the_same_rules_as_wiki_lint(wiki_sandbox):
    """승인 화면이 통과시킨 초안은 lint도 통과해야 한다 — 규칙 사본이 없다."""
    draft = KnowledgeDraft(id="d2", **_body(related="test_item_ontology/없는문서").model_dump())
    v = validate_draft(draft)
    assert not v.publishable
    assert any(i.code == "broken-link" for i in v.errors)


@pytest.mark.parametrize("over,code", [
    ({"title": ""}, "no-title"),
    ({"body": ""}, "no-body"),
    ({"confidence": "certain"}, "bad-confidence"),
    ({"category": "system_errors"}, "bad-category"),   # 생성기 소유 디렉토리
    ({"doc_type": "query"}, "bad-draft-type"),         # golden 경로 담당
])
def test_invalid_drafts_are_reported_before_submission(wiki_sandbox, over, code):
    draft = KnowledgeDraft(id="d3", **_body(**over).model_dump())
    assert code in {i.code for i in validate_draft(draft).errors}


# ------------------------------------------------------------ 승인 흐름


def test_engr_submits_and_admin_approval_makes_it_searchable(session, wiki_sandbox):
    created = rk.create_draft(_body(), db=session)
    assert created["status"] == "draft" and created["validation"]["publishable"]

    # 승인 전에는 위키에 존재하지 않는다 → 챗봇이 볼 수 없다
    assert "runbooks/프로브-카드-교체-판단-기준" not in load_wiki(wiki_sandbox).docs

    submitted = rk.submit_draft(created["id"], db=session)
    assert submitted["status"] == "submitted"

    approved = rk.approve_draft(created["id"], rk.ReviewBody(reviewer="admin_lee"), db=session)
    assert approved["status"] == "published"
    assert approved["doc_path"] == "runbooks/프로브-카드-교체-판단-기준.md"
    assert (wiki_sandbox / approved["doc_path"]).exists()

    # 승인 = 색인. 재시작 없이 바로 검색된다.
    hits = VectorStore().search("프로브 카드 교체 판단", top_k=3)
    assert any(h.source == approved["doc_path"] for h in hits)
    assert next(h for h in hits if h.source == approved["doc_path"]).confidence == "high"


def test_submission_is_blocked_while_errors_remain(session, wiki_sandbox):
    created = rk.create_draft(_body(related="test_item_ontology/없는문서"), db=session)
    with pytest.raises(Exception) as exc:
        rk.submit_draft(created["id"], db=session)
    assert "422" in str(exc.value) or "검증" in str(exc.value)


def test_rejection_requires_a_reason_and_reopens_for_editing(session, wiki_sandbox):
    created = rk.create_draft(_body(), db=session)
    rk.submit_draft(created["id"], db=session)

    with pytest.raises(Exception):
        rk.reject_draft(created["id"], rk.ReviewBody(reviewer="admin_lee", note="  "), db=session)

    rejected = rk.reject_draft(created["id"], rk.ReviewBody(reviewer="admin_lee", note="근거 문서를 추가하세요"), db=session)
    assert rejected["status"] == "rejected" and rejected["review_note"] == "근거 문서를 추가하세요"
    # 반려된 초안은 다시 편집·제출할 수 있다
    rk.update_draft(created["id"], _body(body="## 판단 기준\n보강했습니다."), db=session)
    assert rk.submit_draft(created["id"], db=session)["status"] == "submitted"


def test_published_draft_is_not_editable(session, wiki_sandbox):
    created = rk.create_draft(_body(), db=session)
    rk.submit_draft(created["id"], db=session)
    rk.approve_draft(created["id"], rk.ReviewBody(reviewer="admin"), db=session)
    with pytest.raises(Exception):
        rk.update_draft(created["id"], _body(title="바꿔치기"), db=session)


def test_approve_only_accepts_a_submitted_draft(session, wiki_sandbox):
    created = rk.create_draft(_body(), db=session)   # still draft
    with pytest.raises(Exception):
        rk.approve_draft(created["id"], rk.ReviewBody(reviewer="admin"), db=session)


# ------------------------------------------------------- 피드백에서 시작


def test_draft_can_start_from_a_chat_answer(session, thread, wiki_sandbox):
    from backend.app.core.db import Message
    msg = Message(thread_id=thread.id, role="assistant", content="probe card 마모 시 CONT_RES가 상승합니다.",
                  turn_id="t-1")
    session.add(msg)
    session.commit()

    created = rk.create_from_message(msg.id, rk.DraftBody(author="engr_kim"), db=session)
    assert created["origin"] == "feedback"
    assert created["source_message_id"] == msg.id
    assert "CONT_RES가 상승합니다" in created["body"]   # 백지에서 시작하지 않는다


# --------------------------------------------------------------- 지식 맵


def test_graph_exposes_the_real_link_structure(wiki_sandbox):
    (wiki_sandbox / "concepts").mkdir()
    (wiki_sandbox / "concepts" / "a.md").write_text(
        render_frontmatter(title="A", type="concept", source_status="official", confidence="medium")
        + "# A\n\n[[test_item_ontology/CONT_RES]]\n", encoding="utf-8")

    g = rk.knowledge_graph(load_wiki(wiki_sandbox))
    ids = {n["id"] for n in g["nodes"]}
    assert {"concepts/a", "test_item_ontology/CONT_RES"} <= ids
    assert {"source": "concepts/a", "target": "test_item_ontology/CONT_RES"} in g["edges"]
    cont = next(n for n in g["nodes"] if n["id"] == "test_item_ontology/CONT_RES")
    assert cont["backlinks"] == 1 and cont["indexed"] is True


# ------------------------------------------------------------------ 삭제


def test_draft_can_be_deleted_while_editable(session, wiki_sandbox):
    created = rk.create_draft(_body(), db=session)
    assert rk.delete_draft(created["id"], db=session)["deleted"] is True
    assert [d["id"] for d in rk.list_drafts(db=session)] == []


def test_rejected_draft_can_be_deleted(session, wiki_sandbox):
    created = rk.create_draft(_body(), db=session)
    rk.submit_draft(created["id"], db=session)
    rk.reject_draft(created["id"], rk.ReviewBody(reviewer="admin", note="보강 필요"), db=session)
    assert rk.delete_draft(created["id"], db=session)["deleted"] is True


def test_submitted_draft_cannot_be_deleted_mid_review(session, wiki_sandbox):
    created = rk.create_draft(_body(), db=session)
    rk.submit_draft(created["id"], db=session)
    with pytest.raises(Exception) as exc:
        rk.delete_draft(created["id"], db=session)
    assert "심사 중" in str(exc.value)


def test_published_draft_cannot_be_deleted(session, wiki_sandbox):
    """위키 파일은 남는데 화면에서만 사라지면 추적이 끊긴다."""
    created = rk.create_draft(_body(), db=session)
    rk.submit_draft(created["id"], db=session)
    approved = rk.approve_draft(created["id"], rk.ReviewBody(reviewer="admin"), db=session)
    with pytest.raises(Exception):
        rk.delete_draft(created["id"], db=session)
    # 문서와 기록이 모두 남아 있다
    assert (wiki_sandbox / approved["doc_path"]).exists()
    assert rk.get_draft(created["id"], db=session)["status"] == "published"
