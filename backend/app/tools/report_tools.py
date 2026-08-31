"""report.export — LOCAL. Markdown-structured content -> DOCX or self-contained
HTML. 사외 전송 (external=True) is always approval-required (design doc 7.5) —
enforced by the calling orchestrator node via langgraph interrupt(), not here."""

from __future__ import annotations

import base64
import html as html_escape
from pathlib import Path

from docx import Document

from backend.app.core.config import get_settings
from backend.app.tools.base import ToolContext, ToolResult, tool


def _build_html(title: str, sections: list[dict]) -> str:
    body_parts = []
    for section in sections:
        body_parts.append(f"<h2>{html_escape.escape(section['heading'])}</h2>")
        body_parts.append(f"<p>{html_escape.escape(section['body']).replace(chr(10), '<br>')}</p>")
        image_path = section.get("image_path")
        if image_path and Path(image_path).exists():
            b64 = base64.b64encode(Path(image_path).read_bytes()).decode("ascii")
            body_parts.append(f'<img src="data:image/png;base64,{b64}" alt="{html_escape.escape(section["heading"])}">')

    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<title>{html_escape.escape(title)}</title>
<style>
  body {{ font-family: -apple-system, "Segoe UI", "Malgun Gothic", sans-serif; max-width: 860px;
         margin: 40px auto; padding: 0 20px; color: #1e293b; line-height: 1.6; }}
  h1 {{ border-bottom: 3px solid #2563eb; padding-bottom: 12px; }}
  h2 {{ color: #2563eb; margin-top: 32px; }}
  img {{ max-width: 100%; border: 1px solid #e2e8f0; border-radius: 6px; margin-top: 8px; }}
  p {{ white-space: pre-wrap; }}
</style>
</head>
<body>
<h1>{html_escape.escape(title)}</h1>
{"".join(body_parts)}
</body>
</html>"""


@tool("report.export", location="LOCAL", approval="conditional",
      description="Markdown -> DOCX/HTML 변환 (사외 전송 시 항상 승인)")
def run(ctx: ToolContext, title: str, sections: list[dict], file_name: str,
        external: bool = False, fmt: str = "docx") -> ToolResult:
    out_dir = get_settings().artifacts_dir / "reports"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / file_name

    if fmt == "html":
        out_path.write_text(_build_html(title, sections), encoding="utf-8")
    else:
        doc = Document()
        doc.add_heading(title, level=1)
        for section in sections:
            doc.add_heading(section["heading"], level=2)
            doc.add_paragraph(section["body"])
        doc.save(out_path)

    return ToolResult(
        summary=f"Report exported to {file_name}" + (" (external)" if external else ""),
        data=str(out_path),
        extra={
            "artifact_spec": {
                "name": file_name,
                "kind": "File",
                "size_bytes": out_path.stat().st_size,
                "path": str(out_path),
            }
        },
    )
