"""chip-inspection skill: one die's own evidence — its 15 measurements against
spec limits and against the lot/site distribution, its bin, position (edge
radius), and its neighbourhood (adjacent dies, same wafer, same site fail
rates). This is what turns "Fail Chip Analysis" from a lot analysis that
happens to mention the chip into an analysis *of the chip*."""

from __future__ import annotations

import pandas as pd

from backend.app.skills.base import SkillResult
from simulation.generator.catalog import BIN_BY_NO, TEST_ITEM_BY_NAME

WAFER_RADIUS = 25.0
STEP = 1.6
NEIGHBOR_RANGE = 2  # grid steps in each direction → 5x5 block minus centre


def _status(value: float, lo: float, hi: float) -> str:
    if value < lo:
        return "below_lo"
    if value > hi:
        return "above_hi"
    span = hi - lo
    if span > 0 and min(value - lo, hi - value) / span < 0.1:
        return "marginal"
    return "ok"


def compute(die_df: pd.DataFrame, chip_id: str) -> SkillResult:
    match = die_df[die_df["chip_id"] == chip_id]
    if match.empty:
        raise ValueError(f"chip {chip_id} not in this lot's die data")
    die = match.iloc[0]
    wafer_df = die_df[die_df["wafer_id"] == die["wafer_id"]]
    site_df = wafer_df[wafer_df["site"] == die["site"]]

    rows = []
    for name, item in TEST_ITEM_BY_NAME.items():
        if name not in die_df.columns:
            continue
        v = float(die[name])
        lot_mean, lot_std = float(die_df[name].mean()), float(die_df[name].std() or 0.0)
        site_mean = float(site_df[name].mean())
        rows.append({
            "test_name": name, "unit": item.unit, "value": round(v, 4),
            "lo_limit": item.lo_limit, "hi_limit": item.hi_limit, "status": _status(v, item.lo_limit, item.hi_limit),
            "z_vs_lot": round((v - lot_mean) / lot_std, 2) if lot_std else 0.0,
            "delta_vs_site_mean": round(v - site_mean, 4),
        })
    table = pd.DataFrame(rows)
    status_order = {"above_hi": 0, "below_lo": 0, "marginal": 1, "ok": 2}
    table = table.assign(_o=table["status"].map(status_order)).sort_values(["_o", "z_vs_lot"], key=lambda s: s if s.name == "_o" else -s.abs()).drop(columns="_o")

    out_of_spec = table[table["status"].isin(["above_hi", "below_lo"])]["test_name"].tolist()
    marginal = table[table["status"] == "marginal"]["test_name"].tolist()
    # items worth a scatter: out of spec, marginal, or a lot-level outlier (|z| >= 2) — most extreme first, max 3
    outlier_items = (table[(table["status"] != "ok") | (table["z_vs_lot"].abs() >= 2.0)]
                     .assign(_a=lambda t: t["z_vs_lot"].abs()).sort_values("_a", ascending=False)["test_name"].tolist()[:3])

    x, y = int(die["die_x"]), int(die["die_y"])
    radius_frac = round(((x * STEP) ** 2 + (y * STEP) ** 2) ** 0.5 / WAFER_RADIUS, 3)
    neigh = wafer_df[(wafer_df["die_x"].between(x - NEIGHBOR_RANGE, x + NEIGHBOR_RANGE))
                     & (wafer_df["die_y"].between(y - NEIGHBOR_RANGE, y + NEIGHBOR_RANGE))
                     & (wafer_df["chip_id"] != chip_id)]
    neigh_fail = neigh[neigh["hard_bin"] != 1]
    neigh_bins = neigh_fail["hard_bin"].value_counts().to_dict()

    bin_no = int(die["hard_bin"])
    bin_def = BIN_BY_NO.get(bin_no)
    is_pass = bin_no == 1
    summary = (
        f"chip {chip_id}: Bin {bin_no} ({bin_def.bin_name if bin_def else '?'}) · site {int(die['site'])} · "
        f"tester {die.get('tester_id', '?')} · edge r={radius_frac} · "
        f"out-of-spec {len(out_of_spec)} ({', '.join(out_of_spec) or '-'}) · marginal {len(marginal)} · "
        f"neighbors fail {len(neigh_fail)}/{len(neigh)} · same-site fail {(site_df['hard_bin'] != 1).mean() * 100:.1f}%"
    )
    return SkillResult(
        summary=summary,
        data={
            "chip_id": chip_id, "lot_id": str(die["lot_id"]), "wafer_id": str(die["wafer_id"]),
            "die_x": x, "die_y": y, "site": int(die["site"]), "tester_id": str(die.get("tester_id", "")),
            "hard_bin": bin_no, "bin_name": bin_def.bin_name if bin_def else "", "is_pass": is_pass,
            "bin_description": bin_def.description if bin_def else "",
            "edge_radius_frac": radius_frac, "is_edge": radius_frac >= 0.8,
            "out_of_spec": out_of_spec, "marginal": marginal, "outlier_items": outlier_items,
            "neighbor_count": int(len(neigh)), "neighbor_fail_count": int(len(neigh_fail)),
            "neighbor_fail_bins": {int(k): int(v) for k, v in neigh_bins.items()},
            "same_wafer_fail_pct": round(float((wafer_df["hard_bin"] != 1).mean() * 100), 2),
            "same_site_fail_pct": round(float((site_df["hard_bin"] != 1).mean() * 100), 2),
            "measurements": table,
        },
        artifact_name=f"chip_inspection_{chip_id}",
        preview=table.to_dict(orient="records"),
    )
