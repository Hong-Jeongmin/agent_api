"""chart.scatter — LOCAL. Scatter plot of one test item's measured value
across dies (Pass/Fail colored, spec limit lines) — same matplotlib/Agg
pattern as wafermap_tools.py, for a specific test item instead of a bin map."""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from backend.app.core.config import get_settings  # noqa: E402
from backend.app.tools.base import ToolContext, ToolResult, tool  # noqa: E402
from simulation.generator.catalog import TEST_ITEM_BY_NAME  # noqa: E402


@tool("chart.scatter", location="LOCAL", approval="auto",
      description="Test item 측정값 산점도 (die별, Pass/Fail 색 구분, spec 상하한선 표시)")
def run(ctx: ToolContext, die_df: pd.DataFrame, test_name: str) -> ToolResult:
    item = TEST_ITEM_BY_NAME.get(test_name)
    if item is None:
        raise ValueError(f"Unknown test item: {test_name}")
    if test_name not in die_df.columns:
        raise ValueError(f"die_df has no column for test item {test_name}")

    df = die_df.reset_index(drop=True)
    pass_mask = df["hard_bin"] == 1

    fig, ax = plt.subplots(figsize=(7, 4))
    ax.scatter(df.index[pass_mask], df.loc[pass_mask, test_name], s=8, color="#2ecc71", label="Pass")
    ax.scatter(df.index[~pass_mask], df.loc[~pass_mask, test_name], s=8, color="#e74c3c", label="Fail")
    ax.axhline(item.hi_limit, color="#7f8c8d", linestyle="--", linewidth=1, label="Spec Limit")
    ax.axhline(item.lo_limit, color="#7f8c8d", linestyle="--", linewidth=1)
    ax.set_title(f"{test_name} ({item.unit}) — Measured Value by Die")
    ax.set_xlabel("Die Index")
    ax.set_ylabel(f"{test_name} ({item.unit})")
    ax.legend(fontsize=7, loc="upper right")

    out_dir = get_settings().artifacts_dir / "scatter_plots"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{test_name}_{df['lot_id'].iloc[0]}.png"
    fig.savefig(out_path, dpi=110, bbox_inches="tight")
    plt.close(fig)

    fail_count = int((~pass_mask).sum())
    return ToolResult(
        summary=f"{test_name} scatter plot 생성 ({fail_count}건 fail 표시)",
        data=str(out_path),
        extra={
            "artifact_spec": {
                "name": f"scatter_{test_name}.png",
                "kind": "Image",
                "row_count": len(df),
                "size_bytes": out_path.stat().st_size,
                "path": str(out_path),
            }
        },
    )


@tool("chart.chip_scatter", location="LOCAL", approval="auto",
      description="대상 chip의 outlier 수준 산점도: 같은 wafer의 die를 좌표 순으로 x축에, 측정값을 y축에, "
                  "spec limit·lot 평균±3σ 표시, 대상 chip은 빨간 별로 강조")
def run_chip_scatter(ctx: ToolContext, die_df: pd.DataFrame, chip_id: str, test_name: str) -> ToolResult:
    item = TEST_ITEM_BY_NAME.get(test_name)
    if item is None:
        raise ValueError(f"Unknown test item: {test_name}")
    target = die_df[die_df["chip_id"] == chip_id]
    if target.empty:
        raise ValueError(f"chip {chip_id} not in die data")
    target = target.iloc[0]

    # x axis = die position within the wafer, scanned row by row (die_y, then
    # die_x) so neighbouring x values are physically neighbouring dies
    wafer = die_df[die_df["wafer_id"] == target["wafer_id"]].sort_values(["die_y", "die_x"]).reset_index(drop=True)
    target_idx = int(wafer.index[wafer["chip_id"] == chip_id][0])
    lot_mean, lot_std = float(die_df[test_name].mean()), float(die_df[test_name].std() or 0.0)
    z = (float(target[test_name]) - lot_mean) / lot_std if lot_std else 0.0

    pass_mask = wafer["hard_bin"] == 1
    fig, ax = plt.subplots(figsize=(9, 4.2))
    ax.scatter(wafer.index[pass_mask], wafer.loc[pass_mask, test_name], s=7, color="#95a5a6", alpha=0.6, label="Pass die")
    ax.scatter(wafer.index[~pass_mask], wafer.loc[~pass_mask, test_name], s=9, color="#f1948a", alpha=0.8, label="Fail die")
    ax.scatter([target_idx], [target[test_name]], s=160, marker="*", color="#c0392b", edgecolor="black", zorder=5,
               label=f"target {chip_id}")
    ax.annotate(f"({int(target['die_x'])},{int(target['die_y'])})  z={z:+.2f}",
                (target_idx, target[test_name]), textcoords="offset points", xytext=(8, 8), fontsize=8, color="#c0392b")
    ax.axhline(item.hi_limit, color="#7f8c8d", linestyle="--", linewidth=1, label="Spec limit")
    ax.axhline(item.lo_limit, color="#7f8c8d", linestyle="--", linewidth=1)
    ax.axhline(lot_mean, color="#2980b9", linestyle=":", linewidth=1, label="Lot mean")
    if lot_std:
        ax.axhspan(lot_mean - 3 * lot_std, lot_mean + 3 * lot_std, color="#2980b9", alpha=0.06, label="Lot ±3σ")
    # coordinate ticks: label every ~12th die with its (x,y)
    step = max(1, len(wafer) // 12)
    ticks = list(range(0, len(wafer), step))
    ax.set_xticks(ticks)
    ax.set_xticklabels([f"({int(wafer.loc[i, 'die_x'])},{int(wafer.loc[i, 'die_y'])})" for i in ticks], rotation=45, fontsize=7)
    ax.set_xlabel(f"die position on {target['wafer_id']} (die_x, die_y), row-scan order")
    ax.set_ylabel(f"{test_name} ({item.unit})")
    ax.set_title(f"{test_name} — chip {chip_id} outlier level (z vs lot = {z:+.2f})")
    ax.legend(fontsize=7, loc="upper right", ncol=2)

    out_dir = get_settings().artifacts_dir / "chip_scatter"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{chip_id}_{test_name}.png"
    fig.savefig(out_path, dpi=110, bbox_inches="tight")
    plt.close(fig)

    return ToolResult(
        summary=f"{test_name} chip outlier scatter 생성 — target z={z:+.2f} vs lot ({len(wafer)} die on {target['wafer_id']})",
        data={"path": str(out_path), "z_vs_lot": round(z, 2)},
        extra={
            "artifact_spec": {
                "name": f"chip_scatter_{chip_id}_{test_name}.png",
                "kind": "Image",
                "row_count": len(wafer),
                "size_bytes": out_path.stat().st_size,
                "path": str(out_path),
            }
        },
    )
