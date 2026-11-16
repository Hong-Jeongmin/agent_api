"""Raw test-data upload analysis. The chat SSE endpoint only carries text, so
the Chat screen's "CSV 업로드" mode posts the file here with its thread_id;
this endpoint then behaves like a chat turn — records a user/assistant
Message pair and returns the turn's artifacts — so the result lands in the
same conversation history as every other tool execution."""

from __future__ import annotations

import uuid

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from backend.app.api.deps import StepCounter, get_db, get_or_create_thread
from backend.app.core.db import Message
from backend.app.core.versions import PROMPT_VERSION
from backend.app.orchestrator.service import turn_artifacts
from backend.app.skills import basic_stats, parametric_analysis, site_correlation, tester_correlation
from backend.app.skills.executor import execute_skill
from backend.app.tools.base import ToolContext
from backend.app.tools.executor import execute_tool
from backend.app.tools.stdf_tools import load_lot_die_data
from backend.app.tools.yield_db_tools import read_lot_tables
from simulation.generator.catalog import TEST_ITEMS

router = APIRouter(prefix="/data", tags=["data"])


# --- read-only Lot data for submitted MCP packages (docs/mcp/TOOL_CONTRACT.md) ---
# The scaffold's wati_die/wati_wafers/wati_bins helpers call these. Raw reads
# are not recorded as Runs/Artifacts — same principle as stdf.parse's comment:
# input data is not a deliverable. Scope/auth tokens come with the user model.


def _records(df: pd.DataFrame) -> list[dict]:
    import json
    return json.loads(df.to_json(orient="records"))  # NaN -> null


@router.get("/lots/{lot_id}/die")
def lot_die_data(lot_id: str, wafer_id: str | None = None) -> list[dict]:
    df = load_lot_die_data(lot_id)  # FileNotFoundError -> 404 via the global handler
    if wafer_id:
        # stored ids are lot-prefixed ("ABC123_W01"); accept the short form too
        df = df[df["wafer_id"].isin([wafer_id, f"{lot_id}_{wafer_id}"])]
    return _records(df)


@router.get("/lots/{lot_id}/wafers")
def lot_wafers(lot_id: str) -> list[dict]:
    tables = read_lot_tables(lot_id)
    if tables["lot"].empty:
        raise HTTPException(404, f"Unknown lot: {lot_id}")
    return _records(tables["wafers"])


@router.get("/lots/{lot_id}/bins")
def lot_bins(lot_id: str) -> list[dict]:
    tables = read_lot_tables(lot_id)
    if tables["lot"].empty:
        raise HTTPException(404, f"Unknown lot: {lot_id}")
    return _records(tables["bins"])


@router.post("/analyze")
async def analyze_data(request: Request, db: Session = Depends(get_db)) -> dict:
    content_type = request.headers.get("content-type", "")
    thread_id: str | None = None
    file_name = "uploaded_data"
    csv_text = rows = None

    if content_type.startswith("multipart/form-data"):
        form = await request.form()
        upload = form.get("file")
        if upload is None:
            raise HTTPException(400, "multipart request must include a 'file' field (CSV)")
        csv_text = (await upload.read()).decode("utf-8")
        file_name = upload.filename or file_name
        thread_id = form.get("thread_id") or None
    else:
        body = await request.json()
        rows = body.get("rows")
        if not rows:
            raise HTTPException(400, "JSON body must include a non-empty 'rows' array")
        thread_id = body.get("thread_id")
        file_name = body.get("file_name", file_name)

    thread = get_or_create_thread(db, thread_id, title=f"Data Upload — {file_name}")
    turn_id = uuid.uuid4().hex[:10]
    step = StepCounter()

    db.add(Message(thread_id=thread.id, role="user", content=f"[Test Data Analysis] {file_name} 업로드 분석", turn_id=turn_id))
    db.commit()

    def ctx() -> ToolContext:
        return ToolContext(session=db, thread_id=thread.id, turn_id=turn_id,
                           step_index=step.next(), agent="test_data_analysis")

    import_result = execute_tool(ctx(), "data.import_table", file_name=file_name, csv_text=csv_text, rows=rows)
    df: pd.DataFrame = import_result.data

    response: dict = {
        "thread_id": thread.id,
        "turn_id": turn_id,
        "artifact_id": import_result.artifact_id,
        "row_count": len(df),
        "columns": list(df.columns),
    }
    summaries: list[str] = [f"{file_name}: {len(df):,}행 × {len(df.columns)}열 분석 완료"]

    stats_skill = execute_skill(ctx(), "basic-stats", "LOCAL", basic_stats.compute, df=df)
    response["basic_stats"] = {"summary": stats_skill.summary,
                               "table": stats_skill.data["stats_table"].to_dict(orient="records")}
    summaries.append(f"**기초 통계**: {stats_skill.summary}")

    if any(t.test_name in df.columns for t in TEST_ITEMS):
        param_skill = execute_skill(ctx(), "parametric-analysis", "LOCAL", parametric_analysis.compute, die_df=df)
        response["parametric_analysis"] = {"summary": param_skill.summary,
                                           "table": param_skill.data["cpk_table"].to_dict(orient="records")}
        summaries.append(f"**Parametric(Cpk)**: {param_skill.summary}")

    if {"site", "hard_bin"}.issubset(df.columns):
        site_skill = execute_skill(ctx(), "site-correlation", "LOCAL", site_correlation.compute, die_df=df)
        response["site_correlation"] = {"summary": site_skill.summary,
                                        "table": site_skill.data["site_table"].to_dict(orient="records")}
        summaries.append(f"**Site별 차이**: {site_skill.summary}")

    if {"tester_id", "hard_bin"}.issubset(df.columns):
        tester_skill = execute_skill(ctx(), "tester-correlation", "LOCAL", tester_correlation.compute, die_df=df)
        response["tester_correlation"] = {"summary": tester_skill.summary,
                                          "table": tester_skill.data["tester_table"].to_dict(orient="records")}
        summaries.append(f"**Tester(장비)별 차이**: {tester_skill.summary}")

    answer = "\n\n".join(summaries)
    db.add(Message(thread_id=thread.id, role="assistant", content=answer, turn_id=turn_id, intent="data_analysis_upload",
                   model="offline-rules", prompt_version=PROMPT_VERSION))
    db.commit()

    response["answer"] = answer
    response["artifacts"] = turn_artifacts(db, turn_id)
    return response
