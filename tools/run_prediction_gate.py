#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Run the final pre-match prediction gate.

The gate combines two checks that should pass before a prediction set is treated
as current:

1. Freshness audit: latest match status, lineups, odds drift, and v4 sync.
2. Lineup impact audit: official starters vs expected starters from reports.
3. Artifact validation: prediction CSV, ledger, report, and poster consistency.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

import pandas as pd


PROJECT = Path("/Users/zhangxiaobao/Desktop/世界杯")


def run_step(name: str, command: list[str]) -> int:
    print(f"\n== {name} ==")
    print(" ".join(command))
    completed = subprocess.run(command, cwd=PROJECT)
    return completed.returncode


def parse_actions(path: Path) -> tuple[list[str], pd.DataFrame]:
    audit = pd.read_csv(path, dtype=str).fillna("")
    failures: list[str] = []
    for item in audit.to_dict("records"):
        action = item.get("required_action", "").strip()
        if action and action != "通过":
            match = item.get("match", "")
            failures.append(f"{match}: {action}")
    return failures, audit


def print_next_checks(audit: pd.DataFrame) -> None:
    columns = ["match", "required_action", "next_check_bj", "next_check_reason"]
    available = [col for col in columns if col in audit.columns]
    if not available:
        return
    print("\n== Next checks ==")
    print(audit[available].to_string(index=False))


def parse_lineup_actions(path: Path) -> tuple[list[str], pd.DataFrame]:
    audit = pd.read_csv(path, dtype=str).fillna("")
    failures: list[str] = []
    for item in audit.to_dict("records"):
        action = item.get("required_action", "").strip()
        if not action:
            continue
        pass_actions = {"未到3小时窗口，等待官方首发", "首发兑现，可进入最终盘口复核"}
        if action not in pass_actions:
            failures.append(f"{item.get('match', '')}: {action}")
    return failures, audit


def print_lineup_checks(audit: pd.DataFrame) -> None:
    columns = [
        "match",
        "official_lineups_available",
        "home_starter_count",
        "away_starter_count",
        "home_expected_match_rate",
        "away_expected_match_rate",
        "required_action",
    ]
    available = [col for col in columns if col in audit.columns]
    if not available:
        return
    print("\n== Lineup checks ==")
    print(audit[available].to_string(index=False))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date", required=True)
    parser.add_argument("--event-map", required=True)
    parser.add_argument("--predictions", required=True)
    parser.add_argument("--report-version", required=True)
    parser.add_argument("--freshness-output", required=True)
    parser.add_argument("--lineup-output", default="")
    parser.add_argument("--ledger", default="data/prediction_ledger.csv")
    parser.add_argument("--raw-dir", default="raw")
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()

    freshness_output = Path(args.freshness_output)
    audit_cmd = [
        sys.executable,
        "tools/prematch_freshness_audit.py",
        "--date",
        args.date,
        "--event-map",
        args.event_map,
        "--v4",
        args.predictions,
        "--output",
        args.freshness_output,
        "--ledger",
        args.ledger,
        "--raw-dir",
        args.raw_dir,
    ]
    if args.fetch:
        audit_cmd.append("--fetch")

    lineup_output = Path(args.lineup_output or f"data/{args.date}_lineup_impact_gate.csv")
    lineup_cmd = [
        sys.executable,
        "tools/lineup_impact_audit.py",
        "--date",
        args.date,
        "--event-map",
        args.event_map,
        "--output",
        str(lineup_output),
        "--ledger",
        args.ledger,
        "--raw-dir",
        args.raw_dir,
        "--report-version",
        args.report_version,
    ]
    if args.fetch:
        lineup_cmd.append("--fetch")

    validation_cmd = [
        sys.executable,
        "tools/validate_prediction_outputs.py",
        "--predictions",
        args.predictions,
        "--ledger",
        args.ledger,
        "--report-version",
        args.report_version,
    ]

    audit_code = run_step("Freshness audit", audit_cmd)
    if audit_code != 0:
        return audit_code
    if not freshness_output.exists():
        print(f"PREDICTION GATE FAILED: freshness output missing: {freshness_output}")
        return 1

    action_failures, audit = parse_actions(freshness_output)
    print_next_checks(audit)
    if action_failures:
        print("\nPREDICTION GATE FAILED")
        for failure in action_failures:
            print(f"- {failure}")
        return 1

    lineup_code = run_step("Lineup impact audit", lineup_cmd)
    if lineup_code != 0:
        return lineup_code
    if not lineup_output.exists():
        print(f"PREDICTION GATE FAILED: lineup output missing: {lineup_output}")
        return 1
    lineup_failures, lineup_audit = parse_lineup_actions(lineup_output)
    print_lineup_checks(lineup_audit)
    if lineup_failures:
        print("\nPREDICTION GATE FAILED")
        for failure in lineup_failures:
            print(f"- {failure}")
        return 1

    validation_code = run_step("Artifact validation", validation_cmd)
    if validation_code != 0:
        return validation_code

    print("\nPREDICTION GATE PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
