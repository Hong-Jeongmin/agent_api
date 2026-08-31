"""tester.fetch — REMOTE. In the real architecture this downloads STDF files
from the tester data server. Here the files already sit in
simulation/local_storage/stdf_raw/ (standing in for "already fetched"), so
this tool just reports on that file — conditional approval still applies if
size exceeds the 5GB threshold (design doc 7.5)."""

from __future__ import annotations

from backend.app.core.config import get_settings
from backend.app.tools.base import ToolContext, ToolResult, tool


@tool("tester.fetch", location="REMOTE", approval="conditional",
      description="Tester 서버에서 STDF 파일 다운로드 (조건부 승인: 5GB 초과)")
def run(ctx: ToolContext, lot_id: str) -> ToolResult:
    path = get_settings().stdf_raw_dir / f"{lot_id}.parquet"
    if not path.exists():
        raise FileNotFoundError(f"No STDF file staged for lot {lot_id}")
    size = path.stat().st_size
    return ToolResult(summary=f"STDF file for {lot_id} available ({size / 1e6:.1f}MB)",
                       data={"path": str(path), "size_bytes": size})
