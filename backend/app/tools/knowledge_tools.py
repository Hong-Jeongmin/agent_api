"""knowledge.search — HUB. Hybrid retrieval over the LLM wiki."""

from __future__ import annotations

from backend.app.core.config import get_settings
from backend.app.rag.vector_store import get_vector_store
from backend.app.tools.base import ToolContext, ToolResult, tool
from backend.app.wiki.repository import load_wiki
from backend.app.wiki.schema import RETRIEVAL_EXCLUDED_CATEGORIES


@tool("knowledge.search", location="HUB", approval="auto",
      description="도메인 지식 위키 하이브리드 검색 (Bin 정의, Test Spec, 장비 매뉴얼, 과거 이슈 사례)")
def run(ctx: ToolContext, query: str, top_k: int = 4, exclude_source_prefix: str | None = None,
        min_confidence: str | None = None, expand_links: bool = True) -> ToolResult:
    """exclude_source_prefix: the regression evaluator passes "golden/" so the
    bot cannot read the expert answer sheet it is being graded against.
    expand_links: pull in one [[wikilink]] neighbour of the top hit, so an
    answer can follow the trail the wiki author drew (8D case -> the probe-card
    runbook it cites) instead of re-querying the same terms."""
    settings = get_settings()
    store = get_vector_store()
    hits = store.search(query, top_k=top_k * 2 if exclude_source_prefix else top_k,
                        min_confidence=min_confidence or settings.rag_min_confidence)
    if exclude_source_prefix:
        hits = [h for h in hits if not h.source.startswith(exclude_source_prefix)][:top_k]

    linked: list[str] = []
    if expand_links and hits:
        wiki = load_wiki()
        retrieved = {h.source for h in hits}
        for neighbour in wiki.neighbours(hits[0].source.removesuffix(".md"), limit=3):
            # never point at a doc the retriever is not allowed to read (raw/):
            # naming it here would suggest the bot consulted an unvetted source
            if (neighbour.path not in retrieved
                    and neighbour.category not in RETRIEVAL_EXCLUDED_CATEGORIES):
                linked.append(neighbour.path)

    # similarity is persisted in the artifact preview so knowledge-ops can find
    # low-confidence retrievals (= probable knowledge gaps) after the fact.
    # It stays the raw cosine (see vector_store docstring); `score` is the
    # hybrid rank and is reported alongside, not instead of it.
    preview = [{"source": h.source, "category": h.category, "excerpt": h.text[:200],
                "similarity": round(1 - h.distance, 4), "score": h.score,
                "confidence": h.confidence, "source_status": h.source_status,
                "doc_type": h.doc_type, "title": h.title} for h in hits]
    top_sim = preview[0]["similarity"] if preview else 0.0

    summary = (f"{len(hits)} knowledge chunks retrieved for query: {query!r} "
               f"(top similarity {top_sim:.3f})")
    if linked:
        summary += f" · linked docs: {', '.join(linked)}"

    return ToolResult(
        summary=summary,
        data=hits,
        extra={
            "artifact_spec": {
                "name": "knowledge_search_result",
                "kind": "JSON",
                "row_count": len(hits),
                "size_bytes": sum(len(h.text) for h in hits),
                "preview": preview,
            }
        } if hits else {},
    )
