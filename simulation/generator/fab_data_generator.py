"""Generates fake wafer-test fab data and writes it into the two places that
stand in for REMOTE and LOCAL in the design doc's Hub/Local/Remote split:

  - simulation/remote_db/yield_db.sqlite   (REMOTE Yield/EDS DB: lot/wafer/bin summaries)
  - simulation/local_storage/stdf_raw/*.parquet  (LOCAL: die-level STDF-equivalent)

Only aggregate tables go into the "remote" DB — die-level measurement data
only ever lands in the "local" parquet files, mirroring the design doc's
"대용량 데이터는 Local 보관, Hub/Remote는 요약만" principle.
"""

from __future__ import annotations

import json
import sqlite3
import zlib
from dataclasses import asdict
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
from faker import Faker

from simulation.generator.catalog import (
    ANOMALY_LOT_ID,
    BIN_BY_NO,
    BIN_SIGNATURE_TEST,
    BINS,
    PROCESSES,
    PRODUCTS,
    TEST_ITEM_BY_NAME,
    TEST_ITEM_RELATED_BINS,
    TEST_ITEMS,
    TESTERS,
    TEST_PROGRAMS,
)

ROOT = Path(__file__).resolve().parents[2]
REMOTE_DB_PATH = ROOT / "simulation" / "remote_db" / "yield_db.sqlite"
STDF_RAW_DIR = ROOT / "simulation" / "local_storage" / "stdf_raw"

RNG = np.random.default_rng(42)
fake = Faker()
Faker.seed(42)

WAFER_RADIUS = 25.0
STEP = 1.6
NUM_SITES = 4
NORMAL_LOTS = ["LOT-9F21", "LOT-9F22", "LOT-8C03", "LOT-8C04", "LOT-7A55"]
ALL_LOT_IDS = [ANOMALY_LOT_ID] + NORMAL_LOTS
WAFERS_PER_LOT = 25


def _wafer_die_grid() -> list[tuple[int, int]]:
    coords = []
    n = int(WAFER_RADIUS / STEP) + 1
    for xi in range(-n, n + 1):
        for yi in range(-n, n + 1):
            x, y = xi * STEP, yi * STEP
            if (x * x + y * y) ** 0.5 <= WAFER_RADIUS:
                coords.append((xi, yi))
    return coords


DIE_GRID = _wafer_die_grid()


def _site_for(x: int, y: int) -> int:
    if x >= 0 and y >= 0:
        return 1
    if x < 0 <= y:
        return 2
    if x < 0 and y < 0:
        return 3
    return 4


def _is_edge(x: int, y: int) -> bool:
    r = (x * x + y * y) ** 0.5 * STEP
    return r >= WAFER_RADIUS * 0.8


def _is_anomaly_zone(x: int, y: int) -> bool:
    """Wider edge-ring band used only to size the probe-card-wear anomaly."""
    r = (x * x + y * y) ** 0.5 * STEP
    return r >= WAFER_RADIUS * 0.65


def _pick_fail_bin(is_anomaly_lot: bool, boost_bin7: bool, site: int, rng: np.random.Generator) -> int:
    """Pick which bin a failing die lands in."""
    if is_anomaly_lot and boost_bin7:
        # Probe-card-wear edge-ring signature: Bin7 dominates
        weights = {2: 0.05, 3: 0.05, 4: 0.05, 5: 0.05, 6: 0.05, 7: 0.65, 8: 0.05, 9: 0.05}
    else:
        weights = {2: 0.16, 3: 0.14, 4: 0.14, 5: 0.12, 6: 0.14, 7: 0.10, 8: 0.12, 9: 0.08}
    bins, probs = zip(*weights.items())
    probs = np.array(probs) / sum(probs)
    return int(rng.choice(bins, p=probs))


def _measurement_row(bin_no: int, rng: np.random.Generator) -> dict[str, float]:
    row = {}
    sig_test = BIN_SIGNATURE_TEST.get(bin_no)
    for item in TEST_ITEMS:
        val = rng.normal(item.mean, item.std)
        if item.test_name == sig_test:
            # push the signature test out of spec on whichever side is "worse"
            if rng.random() < 0.5:
                val = item.hi_limit + abs(rng.normal(item.std * 2, item.std))
            else:
                val = item.lo_limit - abs(rng.normal(item.std * 2, item.std))
        elif item.lo_limit == 0 and val < 0:
            # leakage/off currents are magnitudes — a Gaussian tail below zero is
            # unphysical and would make a PASS die look out-of-spec in chip inspection
            val = abs(val)
        row[item.test_name] = round(float(val), 4)
    return row


def _generate_lot_meta(lot_id: str, is_anomaly: bool, rng: np.random.Generator) -> dict:
    start = datetime(2026, 7, 1) + timedelta(days=int(rng.integers(0, 20)), hours=int(rng.integers(0, 23)))
    end = start + timedelta(hours=float(rng.uniform(6, 18)))
    return {
        "lot_id": lot_id,
        "product": rng.choice(PRODUCTS) if not is_anomaly else PRODUCTS[0],
        "process": rng.choice(PROCESSES) if not is_anomaly else PROCESSES[0],
        "tester_id": rng.choice(TESTERS),
        "test_program": rng.choice(TEST_PROGRAMS) if not is_anomaly else TEST_PROGRAMS[0],
        "start_time": start.isoformat(timespec="seconds"),
        "end_time": end.isoformat(timespec="seconds"),
    }


def generate_lot(lot_id: str, is_anomaly: bool) -> tuple[pd.DataFrame, dict, pd.DataFrame, pd.DataFrame]:
    """Returns (die_level_df, lot_meta, wafer_summary_df, bin_summary_df)."""
    # zlib.crc32, not hash(): str hashing is salted per Python process
    # (PYTHONHASHSEED), so hash(lot_id) silently produced different data on
    # every regeneration — no run was reproducible.
    lot_rng = np.random.default_rng(zlib.crc32(lot_id.encode("utf-8")))
    lot_meta = _generate_lot_meta(lot_id, is_anomaly, lot_rng)

    die_records = []
    wafer_rows = []
    bin_rows = []

    for wafer_no in range(1, WAFERS_PER_LOT + 1):
        wafer_id = f"{lot_id}_W{wafer_no:02d}"
        # Wafers within a lot rotate across testers/probers (realistic EDS/CP
        # practice) so tester-correlation analysis has something to compare
        # *within* a single lot — a single lot-wide tester_id (as previously
        # stored only in lot_meta) can't show equipment-driven variance.
        tester_id = TESTERS[(wafer_no - 1) % len(TESTERS)]
        severity = float(lot_rng.uniform(0.7, 1.3)) if is_anomaly else 1.0
        die_bin_counts: dict[int, int] = {b.bin_no: 0 for b in BINS}

        for (xi, yi) in DIE_GRID:
            site = _site_for(xi, yi)
            anomaly_zone = is_anomaly and _is_anomaly_zone(xi, yi) and site in (3, 4)
            base_fail_p = min(0.95, 0.65 * severity) if anomaly_zone else 0.05
            fails = lot_rng.random() < base_fail_p
            bin_no = 1
            if fails:
                bin_no = _pick_fail_bin(is_anomaly, anomaly_zone, site, lot_rng)
            bin_def = BIN_BY_NO[bin_no]
            die_bin_counts[bin_no] += 1

            meas = _measurement_row(bin_no, lot_rng)
            die_records.append({
                "lot_id": lot_id,
                "wafer_id": wafer_id,
                "wafer_no": wafer_no,
                "chip_id": f"{wafer_id}_D{xi}_{yi}",
                "die_x": xi,
                "die_y": yi,
                "site": site,
                "tester_id": tester_id,
                "hard_bin": bin_no,
                "soft_bin": bin_no,
                "bin_name": bin_def.bin_name,
                **meas,
            })

        total = sum(die_bin_counts.values())
        passed = die_bin_counts[1]
        wafer_rows.append({
            "lot_id": lot_id,
            "wafer_id": wafer_id,
            "wafer_no": wafer_no,
            "tester_id": tester_id,
            "total_die": total,
            "pass_die": passed,
            "fail_die": total - passed,
            "yield_pct": round(100.0 * passed / total, 2),
        })
        for bin_no, cnt in die_bin_counts.items():
            if cnt == 0:
                continue
            b = BIN_BY_NO[bin_no]
            bin_rows.append({
                "lot_id": lot_id,
                "wafer_id": wafer_id,
                "bin_no": bin_no,
                "bin_name": b.bin_name,
                "bin_type": b.bin_type,
                "die_count": cnt,
            })

    die_df = pd.DataFrame(die_records)
    wafer_df = pd.DataFrame(wafer_rows)
    bin_df = pd.DataFrame(bin_rows)
    return die_df, lot_meta, wafer_df, bin_df


def main() -> None:
    STDF_RAW_DIR.mkdir(parents=True, exist_ok=True)
    REMOTE_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    if REMOTE_DB_PATH.exists():
        REMOTE_DB_PATH.unlink()

    conn = sqlite3.connect(REMOTE_DB_PATH)
    all_lot_meta = []
    all_wafer = []
    all_bin = []

    for lot_id in ALL_LOT_IDS:
        is_anomaly = lot_id == ANOMALY_LOT_ID
        die_df, lot_meta, wafer_df, bin_df = generate_lot(lot_id, is_anomaly)
        die_df.to_parquet(STDF_RAW_DIR / f"{lot_id}.parquet", index=False)
        all_lot_meta.append(lot_meta)
        all_wafer.append(wafer_df)
        all_bin.append(bin_df)
        total_die = len(die_df)
        yield_pct = wafer_df["pass_die"].sum() / wafer_df["total_die"].sum() * 100
        print(f"  {lot_id}: {WAFERS_PER_LOT} wafers, {total_die} dies, yield {yield_pct:.1f}%"
              f"{'  <-- anomaly lot' if is_anomaly else ''}")

    pd.DataFrame(all_lot_meta).to_sql("lot", conn, if_exists="replace", index=False)
    pd.concat(all_wafer, ignore_index=True).to_sql("wafer", conn, if_exists="replace", index=False)
    pd.concat(all_bin, ignore_index=True).to_sql("bin_summary", conn, if_exists="replace", index=False)

    test_item_rows = []
    for t in TEST_ITEMS:
        row = asdict(t)
        row["related_bin_nos"] = json.dumps(TEST_ITEM_RELATED_BINS.get(t.test_name, []))
        test_item_rows.append(row)
    test_item_df = pd.DataFrame(test_item_rows)
    test_item_df.to_sql("test_item", conn, if_exists="replace", index=False)
    bin_def_df = pd.DataFrame([asdict(b) for b in BINS])
    bin_def_df.to_sql("bin_def", conn, if_exists="replace", index=False)

    conn.execute("CREATE INDEX idx_wafer_lot ON wafer(lot_id)")
    conn.execute("CREATE INDEX idx_bin_lot ON bin_summary(lot_id)")
    conn.execute("CREATE INDEX idx_bin_wafer ON bin_summary(wafer_id)")
    conn.commit()
    conn.close()
    print(f"\nRemote Yield DB written to {REMOTE_DB_PATH}")
    print(f"Local STDF parquet files written to {STDF_RAW_DIR}")


if __name__ == "__main__":
    main()
