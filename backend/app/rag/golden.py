"""Closing the feedback loop — how an approved golden Q/A gets back into the
system.

`apply_entry` writes the corrected answer as a wiki document under
knowledge_wiki/golden/ (so RAG can retrieve it: covers both "knowledge was
missing" and "retrieval missed" — the question phrasing itself becomes
indexed text) and rebuilds the index in place.

`lookup_verified_answer` is the runtime side: before answering a domain
question, check whether an approved golden entry asks (nearly) the same
thing; if so, serve the expert-verified answer directly (covers "generation
error" — no re-generation that could repeat the mistake)."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sqlalchemy.orm import Session

from backend.app.core.config import get_settings
from backend.app.core.db import GoldenDatasetEntry
from backend.app.rag.ingest import build_index
from backend.app.rag.vector_store import reset_vector_store_cache
from backend.app.wiki.parser import render_frontmatter

GOLDEN_DIR_NAME = "golden"
VERIFIED_MATCH_THRESHOLD = 0.55  # cosine on char n-grams of the question text


def golden_doc_path(entry: GoldenDatasetEntry) -> Path:
    return get_settings().knowledge_wiki_dir / GOLDEN_DIR_NAME / f"golden_{entry.id}.md"


def render_golden_doc(entry: GoldenDatasetEntry) -> str:
    sources = [s.strip() for s in (entry.expected_sources or "").split(",") if s.strip()]
    approved_on = (entry.updated_at or datetime.now(timezone.utc)).date().isoformat()
    title = f"검증 답변 — {entry.user_question.strip()[:80]}"
    # An expert reviewed and approved this exact wording, so it enters the wiki
    # as verified-operation/high — the strongest label the contract has.
    header = render_frontmatter(
        title=title, type="query", created=approved_on, updated=approved_on,
        owner=entry.reviewer or None,
        tags=[t.strip() for t in (entry.tags or "").split(",") if t.strip()],
        sources=sources, source_status="verified-operation", confidence="high",
        generated=True,   # rewritten from the DB entry whenever it is re-applied
    )
    lines = [
        f"# {title}",
        "",
        f"> 문서 유형: 도메인 전문가 검증 Q&A (golden dataset) · 검수자: {entry.reviewer or '미기재'} · "
        f"승인일: {approved_on}",
        "",
        "## 질문",
        entry.user_question.strip(),
        "",
        "## 검증 답변",
        entry.corrected_answer.strip(),
    ]
    if sources:
        # as [[wikilinks]] so the golden answer joins the link graph rather
        # than naming its sources in prose the lint cannot check
        lines += ["", "## 근거 문서", *[f"- [[{s.removesuffix('.md')}]]" for s in sources]]
    return header + "\n".join(lines) + "\n"


def apply_entry(session: Session, entry: GoldenDatasetEntry) -> dict:
    if entry.status not in ("approved", "applied"):
        raise ValueError("Only approved entries can be applied.")
    if not entry.corrected_answer.strip():
        raise ValueError("corrected_answer is empty.")
    path = golden_doc_path(entry)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_golden_doc(entry), encoding="utf-8")

    chunk_count = build_index()
    reset_vector_store_cache()  # so the next search loads the new index

    entry.status = "applied"
    entry.applied_at = datetime.now(timezone.utc)
    entry.updated_at = entry.applied_at
    session.commit()
    return {"doc_path": str(path.relative_to(get_settings().knowledge_wiki_dir)).replace("\\", "/"),
            "index_chunks": chunk_count}


def lookup_verified_answer(session: Session, question: str) -> dict | None:
    entries = (session.query(GoldenDatasetEntry)
               .filter(GoldenDatasetEntry.status.in_(("approved", "applied")),
                       GoldenDatasetEntry.corrected_answer != "")
               .all())
    if not entries:
        return None
    vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4))
    matrix = vec.fit_transform([e.user_question for e in entries])
    sims = cosine_similarity(vec.transform([question]), matrix)[0]
    best = int(sims.argmax())
    if sims[best] < VERIFIED_MATCH_THRESHOLD:
        return None
    e = entries[best]
    return {"entry_id": e.id, "similarity": round(float(sims[best]), 3), "question": e.user_question,
            "answer": e.corrected_answer, "reviewer": e.reviewer, "expected_sources": e.expected_sources}
