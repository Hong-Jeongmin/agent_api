"""lot_history.query — REMOTE. Aggregates per-lot yield% and top fail-bin for
other lots of the same product, for trend-analysis. Unlike yield_db.query
(which only allows a single read-only SELECT), this does its own multi-query
join since the aggregation needs a GROUP BY per lot plus a per-lot top-bin
pick that isn't worth expressing as a single caller-supplied SQL string."""

from __future__ import annotations

import sqlite3

import pandas as pd

from backend.app.core.config import get_settings
from backend.app.tools.base import ToolContext, ToolResult, tool


def _connect() -> sqlite3.Connection:
    return sqlite3.connect(get_settings().remote_db_path)


@tool("lot_history.query", location="REMOTE", approval="auto",
      description="동일 product의 과거 Lot별 수율/최다불량Bin 집계 조회 (Trend 분석용)")
def run(ctx: ToolContext, product: str, exclude_lot_id: str, limit: int = 5) -> ToolResult:
    conn = _connect()
    try:
        lots = pd.read_sql(
            "SELECT lot_id, product, start_time FROM lot WHERE product = ? AND lot_id != ? "
            "ORDER BY start_time DESC LIMIT ?",
            conn, params=(product, exclude_lot_id, limit),
        )
        if lots.empty:
            return ToolResult(summary=f"No historical lots found for product {product!r}", data=lots)

        lot_ids = lots["lot_id"].tolist()
        placeholders = ",".join("?" * len(lot_ids))

        wafer_agg = pd.read_sql(
            f"SELECT lot_id, SUM(pass_die) AS pass_die, SUM(total_die) AS total_die "
            f"FROM wafer WHERE lot_id IN ({placeholders}) GROUP BY lot_id",
            conn, params=lot_ids,
        )
        wafer_agg["yield_pct"] = (wafer_agg["pass_die"] / wafer_agg["total_die"] * 100).round(2)

        bin_agg = pd.read_sql(
            f"SELECT lot_id, bin_no, bin_name, SUM(die_count) AS die_count "
            f"FROM bin_summary WHERE lot_id IN ({placeholders}) AND bin_no != 1 "
            f"GROUP BY lot_id, bin_no, bin_name",
            conn, params=lot_ids,
        )
    finally:
        conn.close()

    top_bins = (
        bin_agg.sort_values("die_count", ascending=False)
        .groupby("lot_id", as_index=False)
        .first()[["lot_id", "bin_no", "bin_name"]]
        .rename(columns={"bin_no": "top_bin_no", "bin_name": "top_bin_name"})
    )

    result = lots.merge(wafer_agg[["lot_id", "yield_pct"]], on="lot_id", how="left")
    result = result.merge(top_bins, on="lot_id", how="left")

    return ToolResult(
        summary=f"{len(result)} historical lots aggregated for product {product!r}",
        data=result,
        extra={
            "artifact_spec": {
                "name": "lot_history_result", "kind": "Table", "row_count": len(result),
                "size_bytes": int(result.memory_usage(deep=True).sum()),
                "preview": result.head(5).to_dict(orient="records"),
            }
        } if not result.empty else {},
    )


@tool("yield_db.list_lots_by_date", location="REMOTE", approval="auto",
      description="시작일 기준 기간 내 전체 Lot 조회 (수율/최다불량Bin 포함) — '특정 날짜의 LOT 전체 수집' 진입점")
def list_lots_by_date(ctx: ToolContext, date_from: str, date_to: str) -> ToolResult:
    conn = _connect()
    try:
        lots = pd.read_sql(
            "SELECT lot_id, product, process, tester_id, start_time, end_time FROM lot "
            "WHERE date(start_time) BETWEEN date(?) AND date(?) ORDER BY start_time",
            conn, params=(date_from, date_to),
        )
        if lots.empty:
            return ToolResult(summary=f"No lots found between {date_from} and {date_to}", data=lots)

        lot_ids = lots["lot_id"].tolist()
        placeholders = ",".join("?" * len(lot_ids))

        wafer_agg = pd.read_sql(
            f"SELECT lot_id, SUM(pass_die) AS pass_die, SUM(total_die) AS total_die "
            f"FROM wafer WHERE lot_id IN ({placeholders}) GROUP BY lot_id",
            conn, params=lot_ids,
        )
        wafer_agg["yield_pct"] = (wafer_agg["pass_die"] / wafer_agg["total_die"] * 100).round(2)

        bin_agg = pd.read_sql(
            f"SELECT lot_id, bin_no, bin_name, SUM(die_count) AS die_count "
            f"FROM bin_summary WHERE lot_id IN ({placeholders}) AND bin_no != 1 "
            f"GROUP BY lot_id, bin_no, bin_name",
            conn, params=lot_ids,
        )
    finally:
        conn.close()

    top_bins = (
        bin_agg.sort_values("die_count", ascending=False)
        .groupby("lot_id", as_index=False)
        .first()[["lot_id", "bin_no", "bin_name"]]
        .rename(columns={"bin_no": "top_bin_no", "bin_name": "top_bin_name"})
    )

    result = lots.merge(wafer_agg[["lot_id", "yield_pct"]], on="lot_id", how="left")
    result = result.merge(top_bins, on="lot_id", how="left")

    return ToolResult(
        summary=f"{len(result)} lot(s) found between {date_from} and {date_to}",
        data=result,
        extra={
            "artifact_spec": {
                "name": "lots_by_date_result", "kind": "Table", "row_count": len(result),
                "size_bytes": int(result.memory_usage(deep=True).sum()),
                "preview": result.head(5).to_dict(orient="records"),
            }
        } if not result.empty else {},
    )
