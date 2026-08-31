"""stdf.parse — LOCAL. "Parses" the die-level STDF-equivalent parquet file
for a lot (already sitting in simulation/local_storage/stdf_raw/, standing in
for a file the tester already deposited on the local analysis server)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import pandas as pd

from backend.app.core.config import get_settings
from backend.app.orchestrator.planner import known_lot_ids
from backend.app.tools.base import ToolContext, ToolResult, tool


@lru_cache(maxsize=16)
def _read_parquet_cached(path: str, mtime_ns: int) -> pd.DataFrame:
    # mtime in the key → regenerated simulation data invalidates the cache.
    return pd.read_parquet(path)


def load_lot_die_data(lot_id: str) -> pd.DataFrame:
    path = get_settings().stdf_raw_dir / f"{lot_id}.parquet"
    if not path.exists():
        raise FileNotFoundError(f"No STDF data for lot {lot_id}")
    return _read_parquet_cached(str(path), path.stat().st_mtime_ns)


def _lot_from_chip_id(chip_id: str) -> str | None:
    # chip_id = f"{lot_id}_W{wafer_no:02d}_D{x}_{y}" — the lot is the prefix.
    head, sep, _ = chip_id.rpartition("_W")
    return head if sep else None


@tool("stdf.parse", location="LOCAL", approval="auto",
      description="STDF/ATDF Parquet 파싱 (PRR/PTR/HBR/SBR 추출)")
def run(ctx: ToolContext, lot_id: str) -> ToolResult:
    df = load_lot_die_data(lot_id)
    path = get_settings().stdf_raw_dir / f"{lot_id}.parquet"
    size_bytes = path.stat().st_size
    test_item_cols = [c for c in df.columns if c not in
                       ("lot_id", "wafer_id", "wafer_no", "chip_id", "die_x", "die_y", "site", "tester_id",
                        "hard_bin", "soft_bin", "bin_name")]

    # Raw die-level data is an input, not a deliverable — it is not registered as
    # an Artifact (the parquet lives in LOCAL storage; data.export_table produces
    # the downloadable copy when the user asks for the data itself).
    return ToolResult(
        summary=f"{len(df):,} die x {len(test_item_cols)} test items parsed ({size_bytes / 1e6:.1f}MB)",
        data=df,
    )


@tool("stdf.find_chip", location="LOCAL", approval="auto",
      description="chip_id로 소속 Lot과 die 측정값 조회 (불량 chip id 진입점, req 5)")
def find_chip(ctx: ToolContext, chip_id: str) -> ToolResult:
    """The chip_id embeds its lot_id as a prefix, so we go straight to that
    lot's parquet (O(1) lookup). A full scan over every known lot is kept only
    as a fallback for chip ids that don't follow the generator's naming."""
    guessed = _lot_from_chip_id(chip_id)
    candidates = ([guessed] if guessed else []) + [l for l in known_lot_ids() if l != guessed]
    for lot_id in candidates:
        try:
            df = load_lot_die_data(lot_id)
        except FileNotFoundError:
            continue
        match = df[df["chip_id"] == chip_id]
        if not match.empty:
            row = match.iloc[0].to_dict()
            return ToolResult(summary=f"chip {chip_id} found in lot {lot_id}",
                               data={"lot_id": lot_id, "die": row})
    raise ValueError(f"chip_id '{chip_id}' not found in any known lot.")
