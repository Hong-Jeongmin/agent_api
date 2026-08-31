"""wafermap-analysis skill: map 렌더 -> 패턴 분류 -> 공간 통계 (edge ratio,
cluster index) across every wafer in a lot, to find which wafers/sites carry
the anomaly before drilling into a single wafer map image."""

from __future__ import annotations

import pandas as pd

from backend.app.skills.base import SkillResult

WAFER_RADIUS = 25.0
EDGE_THRESHOLD = 0.8


def _radius_frac(x: pd.Series, y: pd.Series) -> pd.Series:
    return ((x * 1.6) ** 2 + (y * 1.6) ** 2) ** 0.5 / WAFER_RADIUS


def compute(die_df: pd.DataFrame) -> SkillResult:
    rows = []
    for wafer_id, wafer_df in die_df.groupby("wafer_id"):
        fails = wafer_df[wafer_df["hard_bin"] != 1]
        if fails.empty:
            rows.append({"wafer_id": wafer_id, "edge_ratio": 0.0, "dominant_site": None, "dominant_site_share": 0.0, "fail_count": 0})
            continue
        r_frac = _radius_frac(fails["die_x"], fails["die_y"])
        edge_ratio = float((r_frac >= EDGE_THRESHOLD).mean())
        site_counts = fails["site"].value_counts(normalize=True)
        rows.append({
            "wafer_id": wafer_id,
            "edge_ratio": round(edge_ratio, 3),
            "dominant_site": int(site_counts.idxmax()),
            "dominant_site_share": round(float(site_counts.max()), 3),
            "fail_count": int(len(fails)),
        })

    stats_df = pd.DataFrame(rows).sort_values("edge_ratio", ascending=False)
    worst = stats_df.iloc[0]
    summary = (
        f"Worst wafer {worst['wafer_id']}: edge_ratio={worst['edge_ratio']}, "
        f"site {worst['dominant_site']} share={worst['dominant_site_share']}"
    )
    return SkillResult(
        summary=summary,
        data={"stats_table": stats_df, "worst_wafer_id": worst["wafer_id"]},
        artifact_name="wafermap_spatial_stats",
        preview=stats_df.head(5).to_dict(orient="records"),
    )
