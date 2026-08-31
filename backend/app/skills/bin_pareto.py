"""bin-pareto skill: HBR/SBR 집계 -> Pareto -> Bin 정의 매핑."""

from __future__ import annotations

import pandas as pd

from backend.app.skills.base import SkillResult


def compute(bin_df: pd.DataFrame) -> SkillResult:
    fails = bin_df[bin_df["bin_no"] != 1].groupby(["bin_no", "bin_name"], as_index=False)["die_count"].sum()
    fails = fails.sort_values("die_count", ascending=False).reset_index(drop=True)
    total_fail = fails["die_count"].sum()
    fails["pct"] = (fails["die_count"] / total_fail * 100).round(1)
    fails["cum_pct"] = fails["pct"].cumsum().round(1)

    top = fails.iloc[0]
    summary = f"Bin {int(top['bin_no'])} ({top['bin_name']}) accounts for {top['pct']}% of all fails ({int(top['die_count']):,} dies)"

    return SkillResult(
        summary=summary,
        data={"pareto_table": fails, "top_bin_no": int(top["bin_no"]), "top_bin_pct": float(top["pct"])},
        artifact_name="bin_pareto",
        preview=fails.to_dict(orient="records"),
    )
