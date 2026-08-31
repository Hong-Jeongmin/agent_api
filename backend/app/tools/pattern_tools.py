"""pattern.classify — REMOTE(GPU) in the design doc, but implemented as a
rule-based classifier here per design doc risk #5's own recommendation
("초기에는 rule-based로 시작 후 ML 도입 권장")."""

from __future__ import annotations

import pandas as pd

from backend.app.tools.base import ToolContext, ToolResult, tool

WAFER_RADIUS = 25.0
EDGE_THRESHOLD = 0.8


def _radius_frac(x: pd.Series, y: pd.Series) -> pd.Series:
    return ((x * 1.6) ** 2 + (y * 1.6) ** 2) ** 0.5 / WAFER_RADIUS


@tool("pattern.classify", location="REMOTE", approval="auto",
      description="Wafer Map 불량 패턴 분류 (rule-based: edge/center/ring/cluster)")
def run(ctx: ToolContext, die_df: pd.DataFrame, wafer_id: str) -> ToolResult:
    wafer_df = die_df[die_df["wafer_id"] == wafer_id]
    fails = wafer_df[wafer_df["hard_bin"] != 1]
    if fails.empty:
        return ToolResult(summary="No fails to classify", data={"pattern": "none", "edge_ratio": 0.0})

    r_frac = _radius_frac(fails["die_x"], fails["die_y"])
    edge_ratio = float((r_frac >= EDGE_THRESHOLD).mean())

    site_counts = fails["site"].value_counts(normalize=True)
    max_site_share = float(site_counts.max()) if not site_counts.empty else 0.0
    dominant_site = int(site_counts.idxmax()) if not site_counts.empty else None

    if edge_ratio > 0.5 and max_site_share > 0.4:
        pattern = "edge-ring"
    elif edge_ratio > 0.5:
        pattern = "edge"
    elif max_site_share > 0.6:
        pattern = "site-cluster"
    else:
        pattern = "random"

    result = {
        "pattern": pattern,
        "edge_ratio": round(edge_ratio, 3),
        "dominant_site": dominant_site,
        "dominant_site_share": round(max_site_share, 3),
        "fail_count": int(len(fails)),
    }
    return ToolResult(
        summary=f"Pattern classified as '{pattern}' (edge_ratio={edge_ratio:.2f}, site{dominant_site} share={max_site_share:.2f})",
        data=result,
    )
