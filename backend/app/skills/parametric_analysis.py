"""parametric-analysis skill: PTR 분포/Cpk -> site 간 비교 -> limit 근접도."""

from __future__ import annotations

import pandas as pd

from backend.app.skills.base import SkillResult
from simulation.generator.catalog import TEST_ITEMS

CPK_MARGINAL_THRESHOLD = 1.33


def compute(die_df: pd.DataFrame) -> SkillResult:
    rows = []
    for item in TEST_ITEMS:
        if item.test_name not in die_df.columns:
            continue
        values = die_df[item.test_name]
        mean, std = float(values.mean()), float(values.std())
        if std == 0:
            cpk = float("inf")
        else:
            cpk = min(item.hi_limit - mean, mean - item.lo_limit) / (3 * std)
        rows.append({
            "test_name": item.test_name, "unit": item.unit,
            "mean": round(mean, 4), "std": round(std, 4), "cpk": round(cpk, 2),
            "marginal": bool(cpk < CPK_MARGINAL_THRESHOLD),
        })

    table = pd.DataFrame(rows).sort_values("cpk")
    marginal = table[table["marginal"]]
    summary = f"{len(marginal)}/{len(table)} test items have Cpk < {CPK_MARGINAL_THRESHOLD} " \
              f"(worst: {table.iloc[0]['test_name']} Cpk={table.iloc[0]['cpk']})"

    return SkillResult(
        summary=summary,
        data={"cpk_table": table},
        artifact_name="parametric_cpk",
        preview=table.to_dict(orient="records"),
    )
