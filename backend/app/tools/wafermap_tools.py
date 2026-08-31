"""wafermap.render — LOCAL. Renders a bin map image for one wafer."""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from backend.app.core.config import get_settings  # noqa: E402
from backend.app.tools.base import ToolContext, ToolResult, tool  # noqa: E402

BIN_COLORS = {
    1: "#2ecc71", 2: "#e74c3c", 3: "#e67e22", 4: "#f1c40f",
    5: "#9b59b6", 6: "#3498db", 7: "#c0392b", 8: "#1abc9c", 9: "#7f8c8d",
}


@tool("wafermap.render", location="LOCAL", approval="auto",
      description="Bin map / Parametric map 이미지 생성")
def run(ctx: ToolContext, die_df: pd.DataFrame, wafer_id: str) -> ToolResult:
    wafer_df = die_df[die_df["wafer_id"] == wafer_id]
    if wafer_df.empty:
        raise ValueError(f"No die data for wafer {wafer_id}")

    fig, ax = plt.subplots(figsize=(5, 5))
    for bin_no, group in wafer_df.groupby("hard_bin"):
        ax.scatter(group["die_x"], group["die_y"], s=6, color=BIN_COLORS.get(bin_no, "#000"),
                   label=f"Bin {bin_no}")
    ax.set_title(f"Wafer Map — {wafer_id}")
    ax.set_aspect("equal")
    ax.legend(loc="upper right", fontsize=6, markerscale=2)
    ax.set_xticks([])
    ax.set_yticks([])

    out_dir = get_settings().artifacts_dir / "wafermaps"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{wafer_id}.png"
    fig.savefig(out_path, dpi=110, bbox_inches="tight")
    plt.close(fig)

    fail_rate = (wafer_df["hard_bin"] != 1).mean() * 100
    return ToolResult(
        summary=f"Wafer map rendered for {wafer_id} ({fail_rate:.1f}% fail)",
        data=str(out_path),
        extra={
            "artifact_spec": {
                "name": f"wafermap_{wafer_id}.png",
                "kind": "Image",
                "row_count": len(wafer_df),
                "size_bytes": out_path.stat().st_size,
                "path": str(out_path),
            }
        },
    )
