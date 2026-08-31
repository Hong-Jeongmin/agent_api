"""basic-stats skill: 업로드된 임의 test data의 컬럼별 기초통계
(count/mean/std/min/median/max) — 사전 정의된 TEST_ITEMS 카탈로그와 무관하게
어떤 numeric 컬럼에도 적용 가능. parametric-analysis(Cpk, spec limit 필요)와
달리 limit 정보 없이도 동작해 사용자가 직접 올린 데이터를 바로 요약한다."""

from __future__ import annotations

import pandas as pd

from backend.app.skills.base import SkillResult


def compute(df: pd.DataFrame) -> SkillResult:
    numeric_df = df.select_dtypes(include="number")
    if numeric_df.empty:
        return SkillResult(summary="No numeric columns found for basic statistics.",
                            data={"stats_table": pd.DataFrame()})

    stats = numeric_df.describe().T[["count", "mean", "std", "min", "50%", "max"]]
    stats = stats.rename(columns={"50%": "median"}).round(4).reset_index().rename(columns={"index": "column"})

    summary = f"Computed basic statistics for {len(stats)} numeric column(s) across {len(df):,} rows."
    return SkillResult(summary=summary, data={"stats_table": stats}, artifact_name="basic_stats",
                        preview=stats.to_dict(orient="records"))
