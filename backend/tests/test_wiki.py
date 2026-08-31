"""LLM wiki: frontmatter contract, link graph, lint, and hybrid retrieval."""

from pathlib import Path

import pytest

from backend.app.llm.citations import excerpt_from_hit, format_citation, render_knowledge_for_prompt
from backend.app.rag.bm25 import BM25Index, tokenize
from backend.app.rag.vector_store import VectorStore
from backend.app.tools.base import ToolContext
from backend.app.tools.executor import execute_tool
from backend.app.wiki.lint import lint_wiki
from backend.app.wiki.parser import parse_document, render_frontmatter
from backend.app.wiki.repository import load_wiki, render_index
from backend.app.wiki.schema import GENERATED_CATEGORIES, RETRIEVAL_EXCLUDED_CATEGORIES


def _ctx(session, thread) -> ToolContext:
    return ToolContext(session=session, thread_id=thread.id, turn_id="t1", step_index=1, agent="test")


def _write(root: Path, rel: str, text: str) -> Path:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


# --------------------------------------------------------------- parser


def test_parse_document_reads_frontmatter_and_wikilinks(tmp_path):
    p = _write(tmp_path, "system_errors/E-9001_Test.md", """---
title: 테스트 에러
type: runbook
tags: [error-code, E-9001]
source_status: official
confidence: medium
updated: 2026-01-02
owner: Test Engineering
---
# 테스트 에러

조치는 [[equipment_manuals/TESTER-01_manual|장비 매뉴얼]] 참고. [[glossary]] 도 참고.
""")
    doc = parse_document(p, tmp_path)
    assert doc.slug == "system_errors/E-9001_Test"
    assert (doc.type, doc.source_status, doc.confidence) == ("runbook", "official", "medium")
    assert doc.tags == ["error-code", "E-9001"]
    assert doc.updated == "2026-01-02" and doc.owner == "Test Engineering"
    assert doc.related == ["equipment_manuals/TESTER-01_manual", "glossary"]
    assert doc.has_frontmatter and not doc.body.startswith("---")


def test_document_without_frontmatter_falls_back_to_directory_defaults(tmp_path):
    """Legacy docs stay retrievable and honestly labelled instead of unreadable."""
    p = _write(tmp_path, "issue_reports/8D_old.md",
               "# 8D 리포트 — LOT-1\n\n> 문서 유형: 8D Report · 이슈 종결일: 2026-03-04\n")
    doc = parse_document(p, tmp_path)
    assert not doc.has_frontmatter
    assert (doc.type, doc.source_status, doc.confidence) == ("case", "verified-operation", "medium")
    assert doc.updated == "2026-03-04"          # read off the legacy "> ..." line
    assert doc.title == "8D 리포트 — LOT-1"      # read off the H1


def test_malformed_frontmatter_does_not_break_parsing(tmp_path):
    p = _write(tmp_path, "glossary.md", "---\ntitle: [unclosed\n---\n# 용어집\n")
    doc = parse_document(p, tmp_path)
    assert not doc.has_frontmatter and doc.title == "용어집"


def test_render_frontmatter_roundtrips(tmp_path):
    text = render_frontmatter(title="제목", type="concept", tags=["가", "나"],
                              source_status="official", confidence="high") + "# 제목\n"
    doc = parse_document(_write(tmp_path, "a.md", text), tmp_path)
    assert doc.title == "제목" and doc.tags == ["가", "나"] and doc.confidence == "high"


# ----------------------------------------------------------- link graph


def _mini_wiki(tmp_path):
    _write(tmp_path, "system_errors/E-1.md", render_frontmatter(
        title="E-1", type="runbook", source_status="official", confidence="high",
    ) + "# E-1\n\n[[equipment_manuals/M-1]] 참고.\n")
    _write(tmp_path, "equipment_manuals/M-1.md", render_frontmatter(
        title="M-1", type="runbook", source_status="official", confidence="high",
    ) + "# M-1\n\n본문.\n")
    return load_wiki(tmp_path)


def test_backlinks_and_neighbours(tmp_path):
    wiki = _mini_wiki(tmp_path)
    assert wiki.backlinks["equipment_manuals/M-1"] == ["system_errors/E-1"]
    # the manual never links out, but the error that cites it is still context
    assert [d.slug for d in wiki.neighbours("equipment_manuals/M-1")] == ["system_errors/E-1"]
    assert [d.slug for d in wiki.neighbours("system_errors/E-1")] == ["equipment_manuals/M-1"]


def test_resolve_accepts_bare_filename_when_unambiguous(tmp_path):
    wiki = _mini_wiki(tmp_path)
    assert wiki.resolve("M-1") == "equipment_manuals/M-1"
    assert wiki.resolve("nope") is None


def test_render_index_groups_by_type(tmp_path):
    index = render_index(_mini_wiki(tmp_path))
    assert "Runbook" in index and "[[system_errors/E-1\\|E-1]]" in index


# ----------------------------------------------------------------- lint


def test_lint_flags_broken_link_and_bad_confidence(tmp_path):
    _write(tmp_path, "concepts/a.md", render_frontmatter(
        title="A", type="concept", source_status="official", confidence="certain",
    ) + "# A\n\n[[concepts/missing]] 참고.\n")
    codes = {(i.code, i.severity) for i in lint_wiki(load_wiki(tmp_path))}
    assert ("broken-link", "error") in codes
    assert ("bad-confidence", "error") in codes


def test_lint_flags_missing_required_field(tmp_path):
    _write(tmp_path, "concepts/a.md", "---\ntitle: A\ntype: concept\n---\n# A\n")
    issues = [i for i in lint_wiki(load_wiki(tmp_path)) if i.code == "missing-field"]
    assert issues and "source_status" in issues[0].message


def test_shipped_wiki_passes_lint():
    """The wiki that ships with the repo must stay link-clean — the answer path
    prints the source_status it reads off each doc."""
    errors = [i for i in lint_wiki(load_wiki()) if i.severity == "error"]
    assert errors == [], "\n".join(f"{i.doc}: {i.message}" for i in errors)


# ------------------------------------------------------------ retrieval


@pytest.mark.parametrize("text,expected", [
    ("STDF가", "stdf"),        # Korean particle glued to a Latin term
    ("Bin7이", "bin7"),
    ("수율이", "수율"),          # recovered via the Hangul bigram pass
])
def test_tokenizer_splits_korean_particles(text, expected):
    assert expected in tokenize(text)


def test_tokenizer_keeps_identifiers_whole():
    assert "e-2003" in tokenize("E-2003 조치") and "cont_res" in tokenize("CONT_RES 리밋")


def test_bm25_ranks_the_document_holding_the_identifier():
    idx = BM25Index()
    idx.build(["E-2003 site contact check 실패", "E-1001 GPIB 통신 타임아웃", "수율 하락 Bin7"])
    assert int(idx.score("E-2003 조치").argmax()) == 0


def test_hybrid_search_beats_vector_only_on_a_case_lookup():
    """Char-ngram cosine alone answers this with a test-item ontology page;
    the keyword half pulls up the 8D case that actually describes it."""
    store = VectorStore()
    hits = store.search("Bin7 edge fail probe card 마모", top_k=3)
    assert hits[0].source.startswith("issue_reports/8D_bin7_probe_card_wear")


def test_search_carries_frontmatter_through_to_the_hit():
    hit = VectorStore().search("GPIB 통신 타임아웃 조치 방법", top_k=1)[0]
    assert hit.source == "system_errors/E-1001_GPIB_Communication_Timeout.md"
    assert (hit.doc_type, hit.source_status, hit.confidence) == ("runbook", "official", "high")
    assert hit.title and hit.score > 0


def test_min_confidence_filters_out_weaker_docs():
    store = VectorStore()
    query = "Bin6 param low 도핑 균일도"
    assert any(h.confidence == "medium" for h in store.search(query, top_k=5))
    assert all(h.confidence == "high" for h in store.search(query, top_k=5, min_confidence="high"))


def test_distance_stays_raw_cosine_so_gap_detection_keeps_working():
    """knowledge_ops reads `1 - distance` on an absolute scale; the normalized
    hybrid score would put every query's top hit at ~1.0."""
    hits = VectorStore().search("완전히 무관한 질문 고양이 사료 추천", top_k=1)
    assert not hits or (1 - hits[0].distance) < 0.5


# ------------------------------------------------------- tool + citation


def test_knowledge_search_tool_exposes_confidence(session, thread):
    result = execute_tool(_ctx(session, thread), "knowledge.search", query="E-2003 접촉 불량 조치")
    assert result.data
    preview = result.extra["artifact_spec"]["preview"][0]
    assert preview["confidence"] in ("high", "medium", "low")
    assert preview["source_status"] and preview["similarity"] <= 1.0


def test_knowledge_search_expands_one_wikilink_neighbour(session, thread):
    result = execute_tool(_ctx(session, thread), "knowledge.search",
                          query="Bin7 edge fail probe card 마모", expand_links=True)
    assert "linked docs:" in result.summary


def test_citation_line_shows_source_status_and_confidence():
    hit = VectorStore().search("GPIB 통신 타임아웃 조치 방법", top_k=1)[0]
    line = format_citation(excerpt_from_hit(hit))
    assert "공식 문서" in line and "신뢰도 높음" in line


def test_prompt_block_labels_every_document():
    excerpts = [excerpt_from_hit(h) for h in VectorStore().search("probe card 마모", top_k=2)]
    block = render_knowledge_for_prompt(excerpts)
    assert block.count("신뢰도") == len(excerpts)
    assert render_knowledge_for_prompt([]) == "(검색된 지식 문서 없음)"


# ------------------------------------------- authored docs (Obsidian inbox)


def _clip(root: Path, name: str = "clip") -> None:
    _write(root, f"raw/{name}.md", render_frontmatter(
        title="[클리핑] 프로브 카드 수명 개인 의견", type="reference",
        source_status="primary", confidence="low", sources=["https://example.com/x"],
    ) + "# 개인 의견\n\n프로브 카드는 30만 touchdown까지 써도 된다.\n")


def test_raw_clippings_are_held_in_the_wiki_but_never_indexed(tmp_path, monkeypatch):
    """An unvetted clipping outranked a closed 8D case before this exclusion;
    it must stay linkable and lintable without becoming answer material."""
    from backend.app.core.config import get_settings
    from backend.app.rag.ingest import build_index

    _write(tmp_path / "wiki", "system_errors/E-1.md", render_frontmatter(
        title="E-1", type="runbook", source_status="official", confidence="high") + "# E-1\n\n본문.\n")
    _clip(tmp_path / "wiki")

    settings = get_settings()
    monkeypatch.setattr(settings, "knowledge_wiki_dir", tmp_path / "wiki")
    monkeypatch.setattr(settings, "rag_index_dir", tmp_path / "idx")

    wiki = load_wiki(tmp_path / "wiki")
    assert "raw/clip" in wiki.docs                     # held in the wiki
    assert build_index() == 1                          # but only E-1 is indexed
    assert all("raw/" not in h.source for h in VectorStore(tmp_path / "idx").search("touchdown", top_k=5))


def test_index_lists_raw_in_its_own_excluded_section(tmp_path):
    _clip(tmp_path)
    index = render_index(load_wiki(tmp_path))
    assert "Raw — 원문 보관 (검색 색인 제외)" in index
    assert "https://example.com/x" in index


def test_orphan_clipping_is_reported_as_missing_a_write_up(tmp_path):
    _clip(tmp_path)
    orphan = [i for i in lint_wiki(load_wiki(tmp_path)) if i.code == "orphan"]
    assert orphan and "정리본이 없음" in orphan[0].message


def test_obsidian_config_directory_is_not_a_knowledge_source(tmp_path):
    _write(tmp_path, ".obsidian/scratch.md", "# Obsidian 스크래치\n")
    _write(tmp_path, "concepts/a.md", "# A\n")
    assert set(load_wiki(tmp_path).docs) == {"concepts/a"}


def test_generated_docs_are_flagged_so_hand_edits_are_not_invited():
    """Editing a generated doc in Obsidian is silently undone by the next
    run_generate_all — the flag is the only warning an author gets."""
    wiki = load_wiki()
    generated = [d for d in wiki.docs.values() if d.category in GENERATED_CATEGORIES]
    assert generated and all(d.generated for d in generated)
    assert all(d.raw_frontmatter.get("generated") for d in generated)


def test_authored_categories_get_cautious_defaults():
    """A doc nobody labelled is not a doc anyone verified."""
    from backend.app.wiki.schema import defaults_for
    assert defaults_for("raw") == ("reference", "primary", "low")
    assert defaults_for("concepts")[2] == "medium"
    assert "raw" in RETRIEVAL_EXCLUDED_CATEGORIES


def test_store_reloads_when_the_index_is_rebuilt_elsewhere(tmp_path, monkeypatch):
    """The authoring workflow rebuilds the index from a separate process; a
    running server that cached its store at startup would keep answering
    without the doc just written."""
    from backend.app.core.config import get_settings
    from backend.app.rag import vector_store as vs_module
    from backend.app.rag.ingest import build_index

    settings = get_settings()
    monkeypatch.setattr(settings, "knowledge_wiki_dir", tmp_path / "wiki")
    monkeypatch.setattr(settings, "rag_index_dir", tmp_path / "idx")
    monkeypatch.setattr(vs_module, "_store", None)

    _write(tmp_path / "wiki", "concepts/a.md", render_frontmatter(
        title="A", type="concept", source_status="official", confidence="high") + "# A\n\n펀치 스루.\n")
    build_index()
    store = vs_module.get_vector_store()
    assert store.count() == 1 and not store.is_stale()

    # a second doc is authored and the index rebuilt "from the CLI"
    _write(tmp_path / "wiki", "concepts/b.md", render_frontmatter(
        title="B", type="concept", source_status="official", confidence="high") + "# B\n\nDIBL 현상.\n")
    build_index()

    assert store.is_stale()
    assert vs_module.get_vector_store().count() == 2      # picked up without a restart


def test_link_expansion_never_points_at_an_unindexed_clipping(session, thread):
    """A raw/ neighbour would read as "the bot also consulted this", but the
    retriever is not allowed to read it."""
    result = execute_tool(_ctx(session, thread), "knowledge.search",
                          query="IOFF IDDQ 누설전류 서브스레숄드", expand_links=True)
    linked = result.summary.split("linked docs:")[-1] if "linked docs:" in result.summary else ""
    assert "raw/" not in linked


@pytest.mark.parametrize("value,expected", [
    ("2026-08-30T19:56:51+09:00", "2026-08-30"),   # Web Clipper writes an aware timestamp
    ("2026-08-30", "2026-08-30"),
    ("2026-08-30T00:00:00Z", "2026-08-30"),
    ("언젠가", None),                                # unparseable -> fall back to file mtime
])
def test_updated_is_normalized_to_a_plain_date(tmp_path, value, expected):
    """knowledge_ops ages docs by subtracting `updated` from a naive utcnow();
    an aware timestamp raised TypeError and 500'd the whole doc-health report."""
    p = _write(tmp_path, f"raw/c-{abs(hash(value))}.md", f'---\ntitle: A\nupdated: "{value}"\n---\n# A\n')
    assert parse_document(p, tmp_path).updated == expected


def test_doc_health_survives_a_clipper_timestamp(session, tmp_path, monkeypatch):
    from backend.app.core.config import get_settings
    from backend.app.quality.knowledge_ops import docs_health

    _write(tmp_path, "raw/clip.md", '---\ntitle: A\nupdated: 2026-08-30T19:56:51+09:00\n---\n# A\n')
    monkeypatch.setattr(get_settings(), "knowledge_wiki_dir", tmp_path)
    assert docs_health(session, days=7)["doc_count"] == 1
