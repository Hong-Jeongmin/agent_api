"""tester-correlation skill: tester(장비)별 fail rate 비교 + lot의 signature
test item에 대한 tester별 측정 drift(mean/std) 비교 — site-correlation과
동일한 구조이나 probe site가 아닌 tester_id(장비) 기준."""

from __future__ import annotations

import pandas as pd

from backend.app.skills.base import SkillResult


def compute(die_df: pd.DataFrame, focus_test_name: str | None = None) -> SkillResult:
    total_by_tester = die_df.groupby("tester_id").size()
    fail_by_tester = die_df[die_df["hard_bin"] != 1].groupby("tester_id").size()
    fail_rate = (fail_by_tester / total_by_tester * 100).reindex(total_by_tester.index, fill_value=0).round(2)

    table = pd.DataFrame({
        "total_die": total_by_tester,
        "fail_die": fail_by_tester.reindex(total_by_tester.index, fill_value=0),
        "fail_rate_pct": fail_rate,
    }).reset_index().rename(columns={"index": "tester_id"})

    if focus_test_name and focus_test_name in die_df.columns:
        stats = die_df.groupby("tester_id")[focus_test_name].agg(["mean", "std"]).round(4)
        stats.columns = [f"{focus_test_name}_mean", f"{focus_test_name}_std"]
        table = table.merge(stats.reset_index(), on="tester_id", how="left")

    table = table.sort_values("fail_rate_pct", ascending=False)
    worst = table.iloc[0]
    summary = f"Tester {worst['tester_id']} has the highest fail rate ({worst['fail_rate_pct']}%)"
    if focus_test_name and f"{focus_test_name}_mean" in table.columns:
        spread = table[f"{focus_test_name}_mean"].max() - table[f"{focus_test_name}_mean"].min()
        summary += f"; {focus_test_name} mean spread across testers: {round(float(spread), 4)}"

    return SkillResult(
        summary=summary,
        data={"tester_table": table},
        artifact_name="tester_correlation",
        preview=table.to_dict(orient="records"),
    )
