"""db.write / db.delete — REMOTE. Design doc 7.5: these ALWAYS require HITL
approval (enforced by the orchestrator node calling langgraph interrupt()
before this executes). Restricted to a scratch `temp_analysis` table with
parameterized SQL — never accepts a raw table name or WHERE clause from the
caller, so there's no SQL-injection surface even though this is a "write"
tool driven by an LLM-orchestrated agent."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

from backend.app.core.config import get_settings
from backend.app.tools.base import ToolContext, ToolResult, tool


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(get_settings().remote_db_path)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS temp_analysis (id INTEGER PRIMARY KEY AUTOINCREMENT, "
        "note TEXT, created_at TEXT)"
    )
    return conn


@tool("db.write", location="REMOTE", approval="always", description="DB 쓰기 작업 (항상 승인)")
def run_write(ctx: ToolContext, note: str) -> ToolResult:
    conn = _connect()
    try:
        conn.execute(
            "INSERT INTO temp_analysis (note, created_at) VALUES (?, ?)",
            (note, datetime.now(timezone.utc).isoformat()),
        )
        conn.commit()
        row_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
    finally:
        conn.close()
    return ToolResult(summary=f"Inserted temp_analysis row id={row_id}", data={"id": row_id})


@tool("db.delete", location="REMOTE", approval="always", description="DB 삭제 작업 (항상 승인)")
def run_delete(ctx: ToolContext, older_than_iso: str) -> ToolResult:
    conn = _connect()
    try:
        cur = conn.execute("DELETE FROM temp_analysis WHERE created_at < ?", (older_than_iso,))
        conn.commit()
        deleted = cur.rowcount
    finally:
        conn.close()
    return ToolResult(summary=f"Deleted {deleted} rows from temp_analysis older than {older_than_iso}",
                       data={"deleted": deleted})
