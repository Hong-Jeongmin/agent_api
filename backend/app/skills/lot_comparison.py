"""lot-comparison skill: 정상 lot vs 이상 lot 차이 분석 (commonality)."""

from __future__ import annotations

import pandas as pd

from backend.app.skills.base import SkillResult


def _bin_rates(bin_df: pd.DataFrame, total_die: int) -> pd.DataFrame:
    agg = bin_df.groupby(["bin_no", "bin_name"], as_index=False)["die_count"].sum()
    agg["rate_pct"] = (agg["die_count"] / total_die * 100).round(2)
    return agg


def compute(
    lot_a_id: str, lot_a_bin_df: pd.DataFrame, lot_a_total_die: int,
    lot_b_id: str, lot_b_bin_df: pd.DataFrame, lot_b_total_die: int,
) -> SkillResult:
    rates_a = _bin_rates(lot_a_bin_df, lot_a_total_die).rename(columns={"rate_pct": f"{lot_a_id}_pct"})
    rates_b = _bin_rates(lot_b_bin_df, lot_b_total_die).rename(columns={"rate_pct": f"{lot_b_id}_pct"})

    merged = pd.merge(
        rates_a[["bin_no", "bin_name", f"{lot_a_id}_pct"]],
        rates_b[["bin_no", "bin_name", f"{lot_b_id}_pct"]],
        on=["bin_no", "bin_name"], how="outer",
    ).fillna(0)
    merged["delta_pct"] = (merged[f"{lot_a_id}_pct"] - merged[f"{lot_b_id}_pct"]).round(2)
    merged = merged.sort_values("delta_pct", ascending=False)

    biggest = merged.iloc[0]
    summary = (
        f"Bin {int(biggest['bin_no'])} ({biggest['bin_name']}) differs most: "
        f"{lot_a_id}={biggest[f'{lot_a_id}_pct']}% vs {lot_b_id}={biggest[f'{lot_b_id}_pct']}% "
        f"(+{biggest['delta_pct']}pp)"
    )
    return SkillResult(
        summary=summary,
        data={"comparison_table": merged},
        artifact_name="lot_comparison",
        preview=merged.to_dict(orient="records"),
    )
