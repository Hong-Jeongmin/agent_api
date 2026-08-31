"""data.import_table — LOCAL. Parses CSV text or JSON rows into a DataFrame —
the counterpart to data.export_table. Lets a user feed their own test data
into the exact same analysis skills that gathered-from-simulation data runs
through (req 3: "test data를 입력하거나 ... 가져온 data를 가지고 분석")."""

from __future__ import annotations

from io import StringIO

import pandas as pd

from backend.app.tools.base import ToolContext, ToolResult, tool


@tool("data.import_table", location="LOCAL", approval="auto",
      description="CSV 텍스트 또는 JSON rows -> DataFrame 가져오기 (Raw data 직접 입력용)")
def run(ctx: ToolContext, file_name: str, csv_text: str | None = None, rows: list[dict] | None = None) -> ToolResult:
    if csv_text is not None:
        df = pd.read_csv(StringIO(csv_text))
    elif rows:
        df = pd.DataFrame(rows)
    else:
        raise ValueError("data.import_table requires either csv_text or rows.")

    return ToolResult(
        summary=f"{len(df):,} rows imported from {file_name}",
        data=df,
        extra={
            "artifact_spec": {
                "name": file_name,
                "kind": "Table",
                "row_count": len(df),
                "size_bytes": int(df.memory_usage(deep=True).sum()),
                "preview": df.head(5).to_dict(orient="records"),
            }
        },
    )
