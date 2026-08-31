"""Chunks the LLM wiki into the hybrid retrieval index.

Each chunk carries its doc's frontmatter (type/confidence/source_status/tags)
as metadata, so a retrieved passage arrives already labelled with how far the
answer may lean on it — that labelling is the point of the wiki contract, and
it would be lost if chunks were indexed as bare text.

Chunking: structured tables stay whole so the table is never split; narrative
docs split on "## " section headers, with the doc title carried into every
chunk so a section retrieved alone still says what it belongs to.

`raw/` is skipped entirely (schema.RETRIEVAL_EXCLUDED_CATEGORIES) — see the
note there for why an unvetted clipping must not be answer material.
"""

from __future__ import annotations

from backend.app.core.config import get_settings
from backend.app.rag.vector_store import VectorStore
from backend.app.wiki.parser import WikiDoc
from backend.app.wiki.repository import load_wiki
from backend.app.wiki.schema import RETRIEVAL_EXCLUDED_CATEGORIES

STRUCTURED_DOC_TYPES = {"reference"}
# Short docs (error codes, ontology entries) are kept whole: split into
# "## 설명 / ## 원인 / ## 조치" sections their header chunks all look alike
# ("테스트 전산 에러 — E-xxxx ...") and a query for one error code retrieved
# four different docs' title lines while the answer body never surfaced
# (found via the 👎 review queue on 2026-08-28).
WHOLE_DOC_MAX_CHARS = 1500


def _chunk_markdown(text: str) -> list[str]:
    if len(text) <= WHOLE_DOC_MAX_CHARS:
        return [text.strip()]
    sections = text.split("\n## ")
    title = sections[0].strip().splitlines()[0] if sections[0].strip() else ""
    chunks = [sections[0]]
    # carry the document title into every section chunk so a section retrieved
    # on its own still says which document/lot/error it belongs to
    chunks += [f"{title}\n## {s}" if title else f"## {s}" for s in sections[1:]]
    return [c.strip() for c in chunks if c.strip()]


def _chunks_for(doc: WikiDoc) -> list[str]:
    if doc.type in STRUCTURED_DOC_TYPES and doc.category in {"bin_definitions", "test_program_specs"}:
        return [doc.body]
    return _chunk_markdown(doc.body)


def build_index() -> int:
    store = VectorStore()
    wiki = load_wiki(get_settings().knowledge_wiki_dir)

    ids, docs, metas = [], [], []
    for slug in sorted(wiki.docs):
        doc = wiki.docs[slug]
        if doc.category in RETRIEVAL_EXCLUDED_CATEGORIES:
            continue
        for i, chunk in enumerate(_chunks_for(doc)):
            ids.append(f"{doc.path}::{i}")
            docs.append(chunk)
            metas.append({
                "source": doc.path, "category": doc.category, "title": doc.title,
                "doc_type": doc.type, "confidence": doc.confidence,
                "source_status": doc.source_status, "tags": doc.tags, "updated": doc.updated,
            })

    if docs:
        store.build(ids=ids, documents=docs, metadatas=metas)
    return len(docs)


if __name__ == "__main__":
    n = build_index()
    print(f"Indexed {n} knowledge chunks into the RAG vector store.")
