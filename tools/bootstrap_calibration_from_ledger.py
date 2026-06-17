#!/usr/bin/env python3
"""Bootstrap calibration_updates.csv from completed prediction ledger rows."""

from __future__ import annotations

import csv
from pathlib import Path

PROJECT = Path("/Users/zhangxiaobao/Desktop/世界杯")
LEDGER = PROJECT / "data" / "prediction_ledger.csv"
CALIBRATION = PROJECT / "data" / "model" / "calibration_updates.csv"

CALIBRATION_COLUMNS = [
    "date", "match", "team_a", "team_b",
    "prob_a", "prob_draw", "prob_b",
    "market_prob_a", "market_prob_draw", "market_prob_b",
    "lambda_a", "lambda_b", "rho",
    "actual_a", "actual_b",
    "brier_model", "brier_market", "direction_hit",
    "w_model_new", "notes",
]


def parse_score(score: str) -> tuple[int, int] | None:
    if not score or "-" not in score:
        return None
    left, right = score.split("-", 1)
    try:
        return int(left.strip()), int(right.strip())
    except ValueError:
        return None


def brier_3way(pa: float, pd: float, pb: float, actual_a: int, actual_b: int) -> float:
    if actual_a > actual_b:
        target = (1, 0, 0)
    elif actual_a == actual_b:
        target = (0, 1, 0)
    else:
        target = (0, 0, 1)
    return ((pa - target[0]) ** 2 + (pd - target[1]) ** 2 + (pb - target[2]) ** 2) / 3


def direction_hit(pa: float, pd: float, pb: float, actual_a: int, actual_b: int) -> str:
    pred = max([(pa, "A"), (pd, "D"), (pb, "B")])[1]
    actual = "A" if actual_a > actual_b else "D" if actual_a == actual_b else "B"
    return "1" if pred == actual else "0"


def as_float(value: str) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def main() -> None:
    with open(LEDGER, newline="", encoding="utf-8") as f:
        ledger_rows = list(csv.DictReader(f))

    completed = {}
    for row in ledger_rows:
        parsed = parse_score(row.get("actual_score", ""))
        if not parsed:
            continue
        key = row.get("match", "").strip()
        if not key:
            continue
        completed[key] = row

    existing = {}
    if CALIBRATION.exists():
        with open(CALIBRATION, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                if row.get("match"):
                    existing[row["match"]] = row

    for match, row in completed.items():
        actual_a, actual_b = parse_score(row.get("actual_score", "")) or (0, 0)
        pa = as_float(row.get("prob_a_win"))
        pd = as_float(row.get("prob_draw"))
        pb = as_float(row.get("prob_b_win"))
        ma = as_float(row.get("market_prob_a"))
        md = as_float(row.get("market_prob_draw"))
        mb = as_float(row.get("market_prob_b"))
        existing[match] = {
            "date": row.get("date", ""),
            "match": match,
            "team_a": row.get("team_a", ""),
            "team_b": row.get("team_b", ""),
            "prob_a": pa,
            "prob_draw": pd,
            "prob_b": pb,
            "market_prob_a": ma,
            "market_prob_draw": md,
            "market_prob_b": mb,
            "lambda_a": row.get("lam_a", ""),
            "lambda_b": row.get("lam_b", ""),
            "rho": row.get("rho", ""),
            "actual_a": actual_a,
            "actual_b": actual_b,
            "brier_model": round(brier_3way(pa, pd, pb, actual_a, actual_b), 4),
            "brier_market": round(brier_3way(ma, md, mb, actual_a, actual_b), 4) if ma and md and mb else "",
            "direction_hit": direction_hit(pa, pd, pb, actual_a, actual_b),
            "w_model_new": "",
            "notes": "bootstrapped from prediction_ledger; pre-v2 rows may lack lambda, so alpha/delta is not backfilled",
        }

    with open(CALIBRATION, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CALIBRATION_COLUMNS, lineterminator="\n")
        writer.writeheader()
        for match in sorted(existing):
            writer.writerow({col: existing[match].get(col, "") for col in CALIBRATION_COLUMNS})

    print(f"bootstrapped {len(existing)} calibration rows")


if __name__ == "__main__":
    main()
