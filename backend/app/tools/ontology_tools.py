"""ontology.lookup — HUB. Structured lookup into the Test Item Ontology
(category/definition/mechanism/related fail modes) that lives in the
REMOTE Yield DB's `test_item` table (see simulation/generator/catalog.py —
`TestItemDef` + `TEST_ITEM_RELATED_BINS` is the single source that also
generates the matching knowledge_wiki/test_item_ontology/*.md docs).

This is what the Domain Knowledge Agent uses to answer "what does VTH_P1
measure and what does it screen for?" precisely (structured fields) rather
than relying purely on RAG text retrieval, and what the
similar-failure-analysis Skill uses to find which Bins a marginal test item
is associated with before searching Knowledge for past cases."""

from __future__ import annotations

import json
import sqlite3

from backend.app.core.config import get_settings
from backend.app.tools.base import ToolContext, ToolResult, tool
from simulation.generator.catalog import BIN_BY_NO


def _connect() -> sqlite3.Connection:
    return sqlite3.connect(get_settings().remote_db_path)


@tool("ontology.lookup", location="HUB", approval="auto",
      description="Test Item Ontology 조회 (대분류/중분류, definition/mechanism, 연관 Fail Mode)")
def run(ctx: ToolContext, test_name: str) -> ToolResult:
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT test_no, test_name, unit, lo_limit, hi_limit, mean, std, "
            "category_major, category_minor, definition, mechanism, related_bin_nos "
            "FROM test_item WHERE test_name = ?",
            (test_name,),
        ).fetchone()
    finally:
        conn.close()

    if row is None:
        raise ValueError(f"Unknown test item: {test_name}")

    (test_no, name, unit, lo, hi, mean, std, cat_major, cat_minor, definition, mechanism, related_json) = row
    related_bin_nos = json.loads(related_json or "[]")
    related_bins = [
        {"bin_no": b, "bin_name": BIN_BY_NO[b].bin_name, "description": BIN_BY_NO[b].description}
        for b in related_bin_nos if b in BIN_BY_NO
    ]

    data = {
        "test_no": test_no, "test_name": name, "unit": unit, "lo_limit": lo, "hi_limit": hi,
        "mean": mean, "std": std, "category_major": cat_major, "category_minor": cat_minor,
        "definition": definition, "mechanism": mechanism, "related_bins": related_bins,
    }
    summary = f"{name} ({cat_major}/{cat_minor}) — {len(related_bins)} related fail mode(s)"
    return ToolResult(summary=summary, data=data)
