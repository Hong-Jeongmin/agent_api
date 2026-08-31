"""trend-analysis skill: 같은 product의 과거 Lot들 대비 이번 Lot의 수율/최다불량Bin
비율 추이. 비교 대상 Lot 수가 시뮬레이션 데이터 제약으로 적을 수 있으므로, 실제 비교한
Lot 수를 summary에 항상 명시하고 데이터가 없으면 트렌드를 지어내지 않는다."""

from __future__ import annotations

import pandas as pd

from backend.app.skills.base import SkillResult


def compute(
    *,
    current_lot_id: str,
    current_yield_pct: float,
    current_top_bin_no: int,
    history_df: pd.DataFrame,
) -> SkillResult:
    compared_n = len(history_df)
    if compared_n == 0:
        summary = (
            f"비교 가능한 동일 제품의 과거 Lot 데이터가 없어 트렌드 분석을 생략합니다 "
            f"(비교 대상 0건)."
        )
        return SkillResult(
            summary=summary,
            data={"compared_lot_count": 0},
            artifact_name="trend_analysis",
            preview=[],
        )

    avg_hist_yield = float(history_df["yield_pct"].mean())
    yield_delta = current_yield_pct - avg_hist_yield
    if yield_delta < -1.0:
        direction = "악화"
    elif yield_delta > 1.0:
        direction = "개선"
    else:
        direction = "유사"

    same_bin_count = int((history_df["top_bin_no"] == current_top_bin_no).sum())

    summary = (
        f"최근 동일 제품 Lot {compared_n}건 대비 이번 Lot({current_lot_id}) 수율 "
        f"{current_yield_pct:.1f}% (과거 평균 {avg_hist_yield:.1f}%, {direction} {yield_delta:+.1f}%p). "
        f"Bin {current_top_bin_no}(최다 불량)이 과거 {compared_n}건 중 {same_bin_count}건에서도 "
        f"최다 불량 Bin으로 반복됨."
    )

    return SkillResult(
        summary=summary,
        data={
            "compared_lot_count": compared_n,
            "avg_history_yield_pct": round(avg_hist_yield, 2),
            "yield_delta_pct": round(yield_delta, 2),
            "same_top_bin_repeat_count": same_bin_count,
            "history_table": history_df,
        },
        artifact_name="trend_analysis",
        preview=history_df.to_dict(orient="records"),
    )
