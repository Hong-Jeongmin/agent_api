"""data.export_table — LOCAL. Writes any DataFrame out as a downloadable CSV
file artifact. This is what makes raw-data-gathering requests (req 4) actually
end in a file the user can download — before this tool, Table-kind artifacts
only ever had an in-DB preview, never a full-file download."""

from __future__ import annotations

import pandas as pd

from backend.app.core.config import get_settings
from backend.app.tools.base import ToolContext, ToolResult, tool


@tool("data.export_table", location="LOCAL", approval="auto",
      description="DataFrame -> CSV 파일 내보내기 (Raw data 다운로드용)")
def run(ctx: ToolContext, df: pd.DataFrame, file_name: str) -> ToolResult:
    out_dir = get_settings().artifacts_dir / "raw_exports"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / file_name
    df.to_csv(out_path, index=False)

    return ToolResult(
        summary=f"{len(df):,} rows exported to {file_name}",
        data=str(out_path),
        extra={
            "artifact_spec": {
                "name": file_name,
                "kind": "File",
                "row_count": len(df),
                "size_bytes": out_path.stat().st_size,
                "path": str(out_path),
                # the exported file carries its own preview so the gathering
                # result still shows a table inline (stdf_raw is no longer an artifact)
                "preview": df.head(20).to_dict(orient="records"),
            }
        },
    )
