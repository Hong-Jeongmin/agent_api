"""file.read / file.write — LOCAL. Confined to the local artifacts workspace
to avoid path traversal; writes outside it are rejected outright rather than
silently allowed (design doc marks that case "조건부 승인" — here we treat
"conditional" as "not permitted from this tool", the safe simplification)."""

from __future__ import annotations

from pathlib import Path

from backend.app.core.config import get_settings
from backend.app.tools.base import ToolContext, ToolResult, tool


def _resolve_in_workspace(path: str) -> Path:
    root = get_settings().artifacts_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)
    candidate = (root / path).resolve()
    if root not in candidate.parents and candidate != root:
        raise ValueError(f"Path '{path}' escapes the Local artifacts workspace — not permitted.")
    return candidate


@tool("file.read", location="LOCAL", approval="auto", description="파일 I/O 읽기")
def run_read(ctx: ToolContext, path: str) -> ToolResult:
    full_path = _resolve_in_workspace(path)
    if not full_path.exists():
        raise FileNotFoundError(path)
    content = full_path.read_text(encoding="utf-8")
    return ToolResult(summary=f"Read {len(content)} chars from {path}", data=content)


@tool("file.write", location="LOCAL", approval="conditional", description="파일 I/O 쓰기 (Workspace 외부: 조건부 승인)")
def run_write(ctx: ToolContext, path: str, content: str) -> ToolResult:
    full_path = _resolve_in_workspace(path)
    full_path.parent.mkdir(parents=True, exist_ok=True)
    full_path.write_text(content, encoding="utf-8")
    return ToolResult(
        summary=f"Wrote {len(content)} chars to {path}",
        data=str(full_path),
        extra={
            "artifact_spec": {
                "name": path,
                "kind": "File",
                "size_bytes": full_path.stat().st_size,
                "path": str(full_path),
            }
        },
    )
