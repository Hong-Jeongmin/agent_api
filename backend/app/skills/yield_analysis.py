"""yield-analysis skill: lot/wafer 수율 집계 -> trend -> 이상 wafer 탐지."""

from __future__ import annotations

import pandas as pd

from backend.app.skills.base import SkillResult


def compute(wafer_df: pd.DataFrame) -> SkillResult:
    mean_yield = wafer_df["yield_pct"].mean()
    std_yield = wafer_df["yield_pct"].std()
    threshold = mean_yield - 1.5 * std_yield
    anomalous = wafer_df[wafer_df["yield_pct"] < min(threshold, 90.0)].sort_values("yield_pct")

    total_die = int(wafer_df["total_die"].sum())
    total_pass = int(wafer_df["pass_die"].sum())
    lot_yield = round(100.0 * total_pass / total_die, 2)

    summary = (
        f"Lot yield {lot_yield}% across {len(wafer_df)} wafers "
        f"({len(anomalous)} anomalous wafers below {min(threshold, 90.0):.1f}%)"
    )
    preview = wafer_df.sort_values("yield_pct").head(5)[["wafer_id", "yield_pct", "total_die", "fail_die"]].to_dict(orient="records")

    return SkillResult(
        summary=summary,
        data={
            "lot_yield_pct": lot_yield,
            "mean_wafer_yield_pct": round(float(mean_yield), 2),
            "anomalous_wafers": anomalous["wafer_id"].tolist(),
            "wafer_table": wafer_df.sort_values("yield_pct"),
        },
        artifact_name="yield_summary",
        preview=preview,
    )
