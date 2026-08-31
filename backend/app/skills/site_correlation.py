"""site-correlation skill: site별 yield/bin 비교, tester/probe card 상관."""

from __future__ import annotations

import pandas as pd

from backend.app.skills.base import SkillResult


def compute(die_df: pd.DataFrame, focus_bin_no: int | None = None) -> SkillResult:
    total_by_site = die_df.groupby("site").size()
    fail_by_site = die_df[die_df["hard_bin"] != 1].groupby("site").size()
    fail_rate = (fail_by_site / total_by_site * 100).fillna(0).round(2)

    table = pd.DataFrame({"total_die": total_by_site, "fail_die": fail_by_site.reindex(total_by_site.index, fill_value=0),
                           "fail_rate_pct": fail_rate}).reset_index().rename(columns={"index": "site"})

    if focus_bin_no is not None:
        focus_by_site = die_df[die_df["hard_bin"] == focus_bin_no].groupby("site").size()
        total_focus = focus_by_site.sum()
        share = (focus_by_site / total_focus * 100).round(1) if total_focus else focus_by_site
        table[f"bin{focus_bin_no}_share_pct"] = table["site"].map(share).fillna(0)

    table = table.sort_values("fail_rate_pct", ascending=False)
    worst = table.iloc[0]
    summary = f"Site {int(worst['site'])} has the highest fail rate ({worst['fail_rate_pct']}%)"
    if focus_bin_no is not None:
        top_share_col = f"bin{focus_bin_no}_share_pct"
        top_share_row = table.sort_values(top_share_col, ascending=False).iloc[0]
        summary += f"; site {int(top_share_row['site'])} carries {top_share_row[top_share_col]}% of Bin{focus_bin_no} fails"

    return SkillResult(
        summary=summary,
        data={"site_table": table},
        artifact_name="site_correlation",
        preview=table.to_dict(orient="records"),
    )
