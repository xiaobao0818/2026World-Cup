#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Validate pre-match prediction artifacts before they are treated as final.

The validator focuses on invariants that have already caused prediction errors:

- main score must be the top final-distribution cell
- secondary scores must prefer the final 1X2 direction when the direction is clear
- over/under must use the real market line, not a hard-coded 2.5 line
- confidence must be present and model-derived
- reports, posters, and ledger rows must agree with the prediction CSV
"""

from __future__ import annotations

import argparse
import math
import re
import struct
from pathlib import Path

import pandas as pd


EXPECTED_SCORE_POLICY = "main_top1_secondary_directional_from_final_distribution"
DOUYIN_ASPECT = 16 / 9
DOUYIN_ASPECT_TOLERANCE = 0.035


def fail(errors: list[str], message: str) -> None:
    errors.append(message)


def parse_score_list(text: str) -> list[str]:
    return [part.strip() for part in str(text).replace("；", ";").split(";") if part.strip()]


def parse_top_scores(text: str, n: int = 3) -> list[str]:
    scores: list[str] = []
    for part in str(text).split(";"):
        token = part.strip().split(" ")[0]
        if re.fullmatch(r"\d+-\d+", token):
            scores.append(token)
        if len(scores) >= n:
            break
    return scores


def score_outcome_index(score: str) -> int | None:
    match = re.fullmatch(r"(\d+)-(\d+)", str(score).strip())
    if not match:
        return None
    left = int(match.group(1))
    right = int(match.group(2))
    if left > right:
        return 0
    if left == right:
        return 1
    return 2


def favorite_margin(score: str, favorite_is_a: bool) -> int | None:
    match = re.fullmatch(r"(\d+)-(\d+)", str(score).strip())
    if not match:
        return None
    left = int(match.group(1))
    right = int(match.group(2))
    return left - right if favorite_is_a else right - left


def line_text(value: float) -> str:
    value = float(value)
    if value.is_integer():
        return str(int(value))
    return str(value).rstrip("0").rstrip(".")


def expected_confidence(score: float) -> str:
    if score >= 74:
        return "A"
    if score >= 66:
        return "B+"
    if score >= 58:
        return "B"
    if score >= 50:
        return "B-"
    if score >= 40:
        return "C+"
    if score >= 30:
        return "C"
    return "D"


def expected_confidence_from_row(row: pd.Series) -> str:
    reason = str(row.get("confidence_reason", ""))
    cap_match = re.search(r"calibrated_cap=([A-Z][+-]?)", reason)
    if cap_match:
        return cap_match.group(1)
    return expected_confidence(float(row["confidence_score"]))


def png_dimensions(path: Path) -> tuple[int, int] | None:
    try:
        with path.open("rb") as f:
            signature = f.read(8)
            if signature != b"\x89PNG\r\n\x1a\n":
                return None
            length = f.read(4)
            chunk_type = f.read(4)
            if len(length) != 4 or chunk_type != b"IHDR":
                return None
            width, height = struct.unpack(">II", f.read(8))
            return width, height
    except OSError:
        return None


def validate_predictions(pred: pd.DataFrame, errors: list[str]) -> None:
    required = {
        "match",
        "predicted_score",
        "secondary_scores",
        "dc_top_scores",
        "over_under_line",
        "over_under_pick",
        "p_over_line",
        "p_under_line",
        "total_goals_view",
        "confidence",
        "confidence_score",
        "scoreline_selection_policy",
        "secondary_score_selection_note",
        "secondary_score_audit_candidates",
        "big_win_veto_applied",
        "scoreline_constraint_applied",
        "prob_a_win",
        "prob_draw",
        "prob_b_win",
        "favorite_team",
        "favorite_win_by_2_plus",
        "spread_line",
        "market_spread_cover_prob",
        "model_spread_cover_prob",
        "fused_spread_cover_prob",
    }
    missing = sorted(required - set(pred.columns))
    if missing:
        fail(errors, f"prediction CSV missing columns: {missing}")
        return

    for _, row in pred.iterrows():
        match = row["match"]
        secondaries = parse_score_list(row["secondary_scores"])
        if len(secondaries) != 2:
            fail(errors, f"{match}: secondary_scores must contain exactly 2 scores, got {secondaries}")
        if row["predicted_score"] in secondaries:
            fail(errors, f"{match}: predicted_score is duplicated in secondary_scores")

        top1 = parse_top_scores(row["dc_top_scores"], n=1)
        if not top1 or top1[0] != row["predicted_score"]:
            fail(errors, f"{match}: predicted_score={row['predicted_score']} does not match final distribution top1 {top1}")

        if row["scoreline_selection_policy"] != EXPECTED_SCORE_POLICY:
            fail(errors, f"{match}: unexpected scoreline_selection_policy={row['scoreline_selection_policy']}")
        if str(row["big_win_veto_applied"]).lower() not in {"false", "0", ""}:
            fail(errors, f"{match}: big_win_veto_applied must be False")

        final_wdl = [float(row["prob_a_win"]), float(row["prob_draw"]), float(row["prob_b_win"])]
        ordered_wdl = sorted(final_wdl, reverse=True)
        wdl_margin = ordered_wdl[0] - ordered_wdl[1]
        pick_idx = max(range(3), key=lambda idx: final_wdl[idx])
        secondary_outcomes = [score_outcome_index(score) for score in secondaries]
        if any(outcome is None for outcome in secondary_outcomes):
            fail(errors, f"{match}: secondary_scores contain unparsable score(s): {secondaries}")
        elif wdl_margin >= 0.08 and any(outcome != pick_idx for outcome in secondary_outcomes):
            fail(errors, f"{match}: clear 1X2 edge requires directional secondary scores, got {secondaries}")
        elif wdl_margin >= 0.04 and all(outcome != pick_idx for outcome in secondary_outcomes):
            fail(errors, f"{match}: at least one secondary score must follow 1X2 direction, got {secondaries}")

        favorite = str(row.get("favorite_team", "")).strip()
        favorite_is_a = favorite and favorite == str(row.get("team_a", "")).strip()
        favorite_is_b = favorite and favorite == str(row.get("team_b", "")).strip()
        favorite_idx = 0 if favorite_is_a else (2 if favorite_is_b else None)
        if favorite_idx is not None and pick_idx == favorite_idx and float(row["favorite_win_by_2_plus"]) >= 0.35:
            margins = [favorite_margin(score, favorite_is_a) for score in secondaries]
            if all(margin is None or margin < 2 for margin in margins):
                fail(errors, f"{match}: favorite win-by-2+ cluster requires one 2+ margin secondary score, got {secondaries}")

        over = float(row["p_over_line"])
        under = float(row["p_under_line"])
        if not math.isclose(over + under, 1.0, abs_tol=0.002):
            fail(errors, f"{match}: p_over_line + p_under_line != 1 ({over}+{under})")
        expected_pick = "大" if over >= under else "小"
        if row["over_under_pick"] != expected_pick:
            fail(errors, f"{match}: over_under_pick={row['over_under_pick']} but p_over_line={over}, p_under_line={under}")
        view_prefix = f"{expected_pick}{line_text(row['over_under_line'])}"
        if not str(row["total_goals_view"]).startswith(view_prefix):
            fail(errors, f"{match}: total_goals_view={row['total_goals_view']} does not start with {view_prefix}")

        grade = expected_confidence_from_row(row)
        if row["confidence"] != grade:
            fail(errors, f"{match}: confidence={row['confidence']} but score maps to {grade}")

        if abs(float(row["spread_line"])) >= 1.5:
            if str(row["scoreline_constraint_applied"]).lower() not in {"true", "1"}:
                fail(errors, f"{match}: deep spread requires scoreline_constraint_applied=True")
            for col in ["market_spread_cover_prob", "model_spread_cover_prob", "fused_spread_cover_prob"]:
                if pd.isna(row[col]) or str(row[col]) == "":
                    fail(errors, f"{match}: deep spread missing {col}")

        if "referee_status" in pred.columns and str(row.get("referee_status", "")).strip():
            if str(row.get("referee_status", "")).strip().lower() not in {"unknown", "missing", "not_available", "未核到"}:
                referee_required = [
                    "referee_name",
                    "referee_strictness_index",
                    "referee_penalty_index",
                    "referee_red_card_index",
                    "referee_lam_multiplier_a",
                    "referee_lam_multiplier_b",
                    "referee_tail_multiplier",
                ]
                for col in referee_required:
                    if col not in pred.columns or pd.isna(row.get(col)) or str(row.get(col, "")).strip() == "":
                        fail(errors, f"{match}: referee-aware row missing {col}")
                for col in ["referee_lam_multiplier_a", "referee_lam_multiplier_b"]:
                    value = float(row[col])
                    if value < 0.94 or value > 1.06:
                        fail(errors, f"{match}: {col}={value} outside capped referee range")


def validate_ledger(pred: pd.DataFrame, ledger_path: Path, report_version: str, errors: list[str]) -> None:
    if not ledger_path.exists():
        fail(errors, f"ledger missing: {ledger_path}")
        return
    ledger = pd.read_csv(ledger_path)
    for _, row in pred.iterrows():
        match = row["match"]
        hits = ledger[
            ledger["match"].astype(str).eq(str(match))
            & ledger["report_version"].astype(str).eq(report_version)
        ]
        if hits.empty:
            fail(errors, f"{match}: no ledger row for report_version={report_version}")
            continue
        latest = hits.iloc[-1]
        checks = {
            "predicted_score": row["predicted_score"],
            "secondary_scores": "；".join(parse_score_list(row["secondary_scores"])),
            "over_under_pick": row["over_under_pick"],
            "total_goals_view": row["total_goals_view"],
            "confidence": row["confidence"],
        }
        for col, expected in checks.items():
            actual = str(latest.get(col, ""))
            if actual != str(expected):
                fail(errors, f"{match}: ledger {col}={actual!r}, expected {expected!r}")
        if "confidence_score" in ledger.columns:
            actual_score = float(latest.get("confidence_score"))
            if not math.isclose(actual_score, float(row["confidence_score"]), abs_tol=0.01):
                fail(errors, f"{match}: ledger confidence_score={actual_score}, expected {row['confidence_score']}")


def validate_reports_and_posters(pred: pd.DataFrame, ledger_path: Path, report_version: str, errors: list[str]) -> None:
    if not ledger_path.exists():
        return
    ledger = pd.read_csv(ledger_path)
    for _, row in pred.iterrows():
        match = row["match"]
        latest = ledger[
            ledger["match"].astype(str).eq(str(match))
            & ledger["report_version"].astype(str).eq(report_version)
        ]
        if latest.empty:
            continue
        item = latest.iloc[-1]
        report_path = Path(str(item.get("report_path", "")))
        poster_path = Path(str(item.get("poster_path", "")))
        if not report_path.exists():
            fail(errors, f"{match}: report_path missing: {report_path}")
        else:
            text = report_path.read_text(encoding="utf-8")
            required_snippets = [
                str(row["predicted_score"]),
                "；".join(parse_score_list(row["secondary_scores"])),
                f"盘口：{line_text(row['over_under_line'])}；判断：{row['over_under_pick']}",
                str(row["confidence"]),
                report_version,
            ]
            for snippet in required_snippets:
                if snippet not in text:
                    fail(errors, f"{match}: report missing snippet {snippet!r}")
        if not poster_path.exists():
            fail(errors, f"{match}: poster_path missing: {poster_path}")
        else:
            dims = png_dimensions(poster_path)
            if dims is None:
                fail(errors, f"{match}: poster is not a readable PNG: {poster_path}")
            elif dims[1] <= dims[0]:
                fail(errors, f"{match}: poster must be portrait, got {dims[0]}x{dims[1]}")
            elif abs((dims[1] / dims[0]) - DOUYIN_ASPECT) > DOUYIN_ASPECT_TOLERANCE:
                fail(errors, f"{match}: poster must be near Douyin 9:16 ratio, got {dims[0]}x{dims[1]}")
            if poster_path.stat().st_size < 100_000:
                fail(errors, f"{match}: poster file too small: {poster_path.stat().st_size} bytes")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--predictions", required=True)
    parser.add_argument("--ledger", default="data/prediction_ledger.csv")
    parser.add_argument("--report-version", default="")
    parser.add_argument(
        "--core-only",
        action="store_true",
        help="Validate prediction CSV invariants only; skip ledger, report, and poster checks",
    )
    args = parser.parse_args()
    if not args.core_only and not args.report_version:
        parser.error("--report-version is required unless --core-only is used")

    errors: list[str] = []
    pred_path = Path(args.predictions)
    if not pred_path.exists():
        fail(errors, f"prediction CSV missing: {pred_path}")
    else:
        pred = pd.read_csv(pred_path)
        validate_predictions(pred, errors)
        if not args.core_only:
            validate_ledger(pred, Path(args.ledger), args.report_version, errors)
            validate_reports_and_posters(pred, Path(args.ledger), args.report_version, errors)

    if errors:
        print("VALIDATION FAILED")
        for err in errors:
            print(f"- {err}")
        return 1
    print("VALIDATION PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
