"""yield_db.query — REMOTE. Runs a read-only SQL SELECT against the
simulated Yield/EDS DB (simulation/remote_db/yield_db.sqlite)."""

from __future__ import annotations

import sqlite3

import pandas as pd

from backend.app.core.config import get_settings
from backend.app.tools.base import ToolContext, ToolResult, tool


def _connect() -> sqlite3.Connection:
    return sqlite3.connect(get_settings().remote_db_path)


def _assert_read_only(sql: str) -> None:
    normalized = sql.strip().lower()
    if not normalized.startswith("select"):
        raise ValueError("yield_db.query only allows read-only SELECT statements.")
    if ";" in sql.strip().rstrip(";"):
        raise ValueError("Multiple statements are not allowed.")


def estimate_row_count(sql: str) -> int:
    _assert_read_only(sql)
    conn = _connect()
    try:
        count_sql = f"SELECT COUNT(*) FROM ({sql})"
        return conn.execute(count_sql).fetchone()[0]
    finally:
        conn.close()


def read_lot_tables(lot_id: str) -> dict[str, pd.DataFrame]:
    """Per-lot read-only summaries for the MCP package data API
    (GET /data/lots/{lot_id}/wafers|bins — docs/mcp/TOOL_CONTRACT.md). Kept
    here so the SQL stays in the tool module, not in a route."""
    conn = _connect()
    try:
        return {
            "lot": pd.read_sql("SELECT * FROM lot WHERE lot_id = ?", conn, params=(lot_id,)),
            "wafers": pd.read_sql("SELECT * FROM wafer WHERE lot_id = ?", conn, params=(lot_id,)),
            "bins": pd.read_sql("SELECT * FROM bin_summary WHERE lot_id = ?", conn, params=(lot_id,)),
        }
    finally:
        conn.close()


@tool("yield_db.query", location="REMOTE", approval="conditional",
      description="Yield/EDS DB SELECT 조회 (조건부 승인: 100만 행 초과)")
def run(ctx: ToolContext, sql: str) -> ToolResult:
    _assert_read_only(sql)
    conn = _connect()
    try:
        df = pd.read_sql(sql, conn)
    finally:
        conn.close()

    # Intermediate query — recorded as a Run (row count in the summary) but not
    # registered as an Artifact: a single analysis turn issued 4–6 of these and
    # they were pure noise in the Workspace / inline cards.
    return ToolResult(summary=f"{len(df):,} rows returned from Yield DB", data=df)
