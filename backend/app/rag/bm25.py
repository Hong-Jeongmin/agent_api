"""BM25 lexical scoring — the keyword half of the hybrid retriever.

Why it earns its place next to the existing char-ngram TF-IDF: cosine over
character n-grams spreads a query's weight across every overlapping 2~4-gram,
so an exact identifier ("E-2003", "LOT-7Q88", "CONT_RES") scores only slightly
above a doc that merely shares Korean morphology. BM25 over whole terms gives
those identifiers their full IDF, which is exactly what fab-floor questions key
on.

The tokenizer is the part that has to be Korean-aware: Korean attaches
particles straight onto Latin terms with no space ("STDF가", "Bin7이"), so a
whitespace/word tokenizer would emit one opaque token that never matches "STDF"
in the docs — the same failure the TF-IDF side works around by going
char-level. Here we split on script boundaries instead, and keep hyphen/
underscore identifiers whole.
"""

from __future__ import annotations

import re

import numpy as np
from scipy import sparse
from sklearn.feature_extraction.text import CountVectorizer

K1 = 1.5   # term-frequency saturation
B = 0.75   # length normalization

# "E-2003", "LOT-7Q88", "CONT_RES", "TP_A1_REV2.6" — kept whole, before the
# script-run pass below splits them apart.
_IDENTIFIER_RE = re.compile(r"[A-Za-z][A-Za-z0-9]*(?:[-_.][A-Za-z0-9]+)+")
# Maximal runs of one script: latin+digits, or Hangul syllables.
_RUN_RE = re.compile(r"[A-Za-z0-9]+|[가-힣]+")
_HANGUL_ONLY_RE = re.compile(r"\A[가-힣]+\Z")


def tokenize(text: str) -> list[str]:
    """Script-boundary tokenizer. "STDF가" -> ["stdf", "가"]; "E-2003" is also
    kept whole so the identifier matches as one term."""
    lowered = text.lower()
    tokens = [m.group(0) for m in _IDENTIFIER_RE.finditer(lowered)]
    for m in _RUN_RE.finditer(lowered):
        run = m.group(0)
        tokens.append(run)
        # Korean compounds carry their particle in the same run ("수율이"), so
        # index 2-grams as well to recover the stem.
        if _HANGUL_ONLY_RE.match(run) and len(run) > 2:
            tokens.extend(run[i:i + 2] for i in range(len(run) - 1))
    return tokens


class BM25Index:
    """Precomputes the BM25 document-term weight matrix so scoring a query is
    a column gather plus a row sum."""

    def __init__(self) -> None:
        self.vectorizer: CountVectorizer | None = None
        self.weights: sparse.csc_matrix | None = None

    def build(self, documents: list[str]) -> None:
        self.vectorizer = CountVectorizer(analyzer=tokenize, min_df=1)
        counts = self.vectorizer.fit_transform(documents).tocsr().astype(np.float64)

        n_docs = counts.shape[0]
        doc_len = np.asarray(counts.sum(axis=1)).ravel()
        avgdl = float(doc_len.mean()) if n_docs else 0.0
        df = np.asarray((counts > 0).sum(axis=0)).ravel()
        idf = np.log(1.0 + (n_docs - df + 0.5) / (df + 0.5))

        # tf * (k1 + 1) / (tf + k1 * (1 - b + b * dl / avgdl)), done on the
        # sparse data array — the denominator only varies per row.
        norm = K1 * (1 - B + B * (doc_len / avgdl if avgdl else np.zeros_like(doc_len)))
        coo = counts.tocoo()
        tf = coo.data
        data = tf * (K1 + 1) / (tf + norm[coo.row])
        data *= idf[coo.col]
        self.weights = sparse.coo_matrix((data, (coo.row, coo.col)), shape=counts.shape).tocsc()

    def score(self, query: str) -> np.ndarray:
        """Per-document BM25 score for the query (zeros when unbuilt)."""
        if self.vectorizer is None or self.weights is None:
            return np.zeros(0)
        vocab = self.vectorizer.vocabulary_
        cols = [vocab[t] for t in tokenize(query) if t in vocab]
        if not cols:
            return np.zeros(self.weights.shape[0])
        return np.asarray(self.weights[:, cols].sum(axis=1)).ravel()
