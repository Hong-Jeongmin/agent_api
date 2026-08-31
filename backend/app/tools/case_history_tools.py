"""case_history.search — HUB. Queries the Hub DB's AnalysisCase log (see
backend/app/core/db.py, backend/app/core/tracking.py::record_case) for past
completed analyses matching the same signature test item or fail bin — this
is what makes 유사불량 분석 actually learn from prior turns, as opposed to
knowledge.search which only ever searches the static RAG wiki."""

from __future__ import annotations

from sqlalchemy import or_

from backend.app.core.db import AnalysisCase
from backend.app.tools.base import ToolContext, ToolResult, tool


@tool("case_history.search", location="HUB", approval="auto",
      description="과거 분석 이력(AnalysisCase) 조회 — 동일 signature test/Bin 기준 유사 사례")
def run(ctx: ToolContext, test_name: str | None = None, bin_no: int | None = None, top_k: int = 3) -> ToolResult:
    query = ctx.session.query(AnalysisCase)
    filters = []
    if test_name:
        filters.append(AnalysisCase.signature_test_name == test_name)
    if bin_no is not None:
        filters.append(AnalysisCase.top_bin_no == bin_no)
    if filters:
        query = query.filter(or_(*filters))
    rows = query.order_by(AnalysisCase.created_at.desc()).limit(top_k).all()

    hits = [
        {
            "lot_id": r.lot_id, "top_bin_no": r.top_bin_no, "bin_name": r.bin_name,
            "signature_test_name": r.signature_test_name, "pattern": r.pattern,
            "yield_pct": r.yield_pct, "root_cause_summary": r.root_cause_summary,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]
    return ToolResult(summary=f"{len(hits)} past analysis case(s) found", data=hits)
