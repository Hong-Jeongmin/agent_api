"""Hybrid RAG retriever over the Domain Knowledge wiki: BM25 (keyword) fused
with TF-IDF cosine (vector), both local and offline.

The vector side is TF-IDF char_wb n-grams + cosine rather than an ONNX/torch
embedding model, for reliability — a few MB of NumPy math instead of a ~90MB
neural net needing a chunky inference-session allocation, so it stays robust on
modest hardware while still doing semantic-ish retrieval over this (formulaic,
keyword-rich) domain text. The keyword side (bm25.py) restores the exact-term
precision char n-grams dilute. Scores are max-normalized per query and mixed
`kw * w + vec * (1 - w)`; see Settings.rag_keyword_weight.

`distance` deliberately stays `1 - cosine`, NOT `1 - hybrid`: knowledge_ops
reads the resulting `similarity` on an absolute scale to flag probable
knowledge gaps (Settings.rag_low_similarity), and normalized hybrid scores put
the top hit at ~1.0 for every query, gap or not. Ranking uses `score`; the gap
signal keeps using `distance`.
"""

from __future__ import annotations

import pickle
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from backend.app.core.config import get_settings
from backend.app.rag.bm25 import BM25Index

STORE_VERSION = 2


@dataclass
class KnowledgeHit:
    text: str
    source: str
    category: str
    distance: float          # 1 - cosine similarity (lower = closer); absolute scale
    score: float = 0.0       # fused hybrid score, 0..1 within this query's results
    bm25: float = 0.0        # raw BM25, before normalization
    # --- wiki frontmatter, carried through so the answer can cite it ---
    title: str = ""
    doc_type: str = ""
    confidence: str = ""
    source_status: str = ""
    tags: list[str] = field(default_factory=list)
    updated: str | None = None


def _normalize(scores: np.ndarray) -> np.ndarray:
    top = float(scores.max()) if scores.size else 0.0
    return scores / top if top > 0 else scores


class VectorStore:
    def __init__(self, persist_dir: str | Path | None = None) -> None:
        settings = get_settings()
        self._path = Path(persist_dir or settings.rag_index_dir) / "tfidf_store.pkl"
        self._vectorizer: TfidfVectorizer | None = None
        self._matrix = None
        self._bm25: BM25Index | None = None
        self._documents: list[str] = []
        self._metadatas: list[dict] = []
        self._mtime: float | None = None
        self._load()

    def _load(self) -> None:
        if not self._path.exists():
            return
        with open(self._path, "rb") as f:
            state = pickle.load(f)
        self._vectorizer = state["vectorizer"]
        self._matrix = state["matrix"]
        self._documents = state["documents"]
        self._metadatas = state["metadatas"]
        # A v1 index (vector-only) still loads and serves; it just scores
        # without the keyword half until the next build_rag_index run.
        self._bm25 = state.get("bm25")
        self._mtime = self._path.stat().st_mtime

    def reset(self) -> None:
        self._vectorizer = None
        self._matrix = None
        self._bm25 = None
        self._documents = []
        self._metadatas = []
        if self._path.exists():
            self._path.unlink()

    def build(self, ids: list[str], documents: list[str], metadatas: list[dict]) -> None:
        self._documents = documents
        self._metadatas = metadatas
        # char_wb n-grams (not word tokens) because Korean queries routinely
        # attach particles directly to English terms with no space
        # (e.g. "STDF가", "Bin7이") — word-boundary tokenization would treat
        # those as single opaque tokens and never match "STDF" in the docs.
        self._vectorizer = TfidfVectorizer(max_features=50000, analyzer="char_wb", ngram_range=(2, 4))
        self._matrix = self._vectorizer.fit_transform(documents)
        self._bm25 = BM25Index()
        self._bm25.build(documents)

        self._path.parent.mkdir(parents=True, exist_ok=True)
        with open(self._path, "wb") as f:
            pickle.dump({
                "version": STORE_VERSION,
                "vectorizer": self._vectorizer, "matrix": self._matrix, "bm25": self._bm25,
                "documents": self._documents, "metadatas": self._metadatas,
            }, f)

    def is_stale(self) -> bool:
        """True when the index file on disk is newer than what is in memory —
        i.e. `build_rag_index` ran in another process (the documented authoring
        workflow) while this one was serving."""
        return self._path.exists() and self._path.stat().st_mtime != self._mtime

    def count(self) -> int:
        return len(self._documents)

    def search(self, query: str, top_k: int = 4, min_confidence: str | None = None) -> list[KnowledgeHit]:
        """min_confidence ("high"/"medium"/"low") drops docs the wiki labels as
        less trustworthy than the caller is willing to answer from."""
        if not self._documents or self._vectorizer is None:
            return []
        settings = get_settings()

        cosine = cosine_similarity(self._vectorizer.transform([query]), self._matrix)[0]
        keyword = self._bm25.score(query) if self._bm25 is not None else np.zeros_like(cosine)
        if keyword.shape != cosine.shape:      # stale index; fall back to vector-only
            keyword = np.zeros_like(cosine)

        w = settings.rag_keyword_weight
        fused = w * _normalize(keyword) + (1 - w) * _normalize(cosine)

        allowed = None
        if min_confidence:
            from backend.app.wiki.schema import meets_confidence
            allowed = [meets_confidence(m.get("confidence", "low"), min_confidence) for m in self._metadatas]

        hits: list[KnowledgeHit] = []
        for i in fused.argsort()[::-1]:
            if len(hits) >= top_k:
                break
            if fused[i] <= 0:
                continue
            if allowed is not None and not allowed[i]:
                continue
            meta = self._metadatas[i]
            hits.append(KnowledgeHit(
                text=self._documents[i], source=meta.get("source", ""), category=meta.get("category", ""),
                distance=round(1 - float(cosine[i]), 4),
                score=round(float(fused[i]), 4), bm25=round(float(keyword[i]), 4),
                title=meta.get("title", ""), doc_type=meta.get("doc_type", ""),
                confidence=meta.get("confidence", ""), source_status=meta.get("source_status", ""),
                tags=meta.get("tags", []), updated=meta.get("updated"),
            ))
        return hits


_store: VectorStore | None = None


def get_vector_store() -> VectorStore:
    """The process-wide store, re-read whenever the index file changes.

    Without the staleness check a running server keeps answering from the index
    it loaded at startup: `python -m backend.scripts.build_rag_index` writes a
    new one from a separate process, so nothing in this one would ever notice,
    and a freshly authored wiki doc stays invisible until the next restart.
    """
    global _store
    if _store is None or _store.is_stale():
        _store = VectorStore()
    return _store


def reset_vector_store_cache() -> None:
    """Drops the process-wide store so the next get_vector_store() re-reads the
    index from disk — used after a rebuild (golden doc write, reindex)."""
    global _store
    _store = None
