#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Evaluate completed rows in prediction_ledger.csv.

The output is a structured audit table. It keeps old report rows intact and
adds repeatable checks for 1X2, exact score, secondary score, totals, handicap,
and v4 win-margin clusters.
"""

from __future__ import annotations

import argparse
import math
import re
from pathlib import Path
from typing import Any

import pandas as pd


PROJECT = Path("/Users/zhangxiaobao/Desktop/世界杯")
DEFAULT_LEDGER = PROJECT / "data" / "prediction_ledger.csv"
DEFAULT_OUTPUT = PROJECT / "data" / "prediction_evaluation_latest.csv"


def clean(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and math.isnan(value):
        return ""
    text = str(value).strip()
    return "" if text.lower() == "nan" else text


def to_float(value: Any) -> float | None:
    text = clean(value)
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        match = re.search(r"[-+]?\d+(?:\.\d+)?", text)
        return float(match.group(0)) if match else None


def parse_score(value: Any) -> tuple[int, int] | None:
    text = clean(value)
    match = re.search(r"(\d+)\s*[-:]\s*(\d+)", text)
    if not match:
        return None
    return int(match.group(1)), int(match.group(2))


def parse_secondary_scores(value: Any) -> set[tuple[int, int]]:
    scores: set[tuple[int, int]] = set()
    for part in re.split(r"[;；,，/、\s]+", clean(value)):
        score = parse_score(part)
        if score:
            scores.add(score)
    return scores


def actual_outcome(score: tuple[int, int]) -> str:
    if score[0] > score[1]:
        return "A"
    if score[0] < score[1]:
        return "B"
    return "D"


def pick_outcome(row: pd.Series) -> str:
    pick = clean(row.get("win_draw_loss_pick"))
    team_a = clean(row.get("team_a"))
    team_b = clean(row.get("team_b"))
    if "平" in pick:
        return "D"
    if team_a and team_a in pick:
        return "A"
    if team_b and team_b in pick:
        return "B"
    if pick.endswith("胜") and team_a and pick.startswith(team_a):
        return "A"
    if pick.endswith("胜") and team_b and pick.startswith(team_b):
        return "B"
    probs = [to_float(row.get("prob_a_win")), to_float(row.get("prob_draw")), to_float(row.get("prob_b_win"))]
    if all(prob is not None for prob in probs):
        return ["A", "D", "B"][max(range(3), key=lambda idx: float(probs[idx]))]
    return ""


def pick_label(row: pd.Series) -> str:
    pick = clean(row.get("win_draw_loss_pick"))
    if pick:
        return pick
    outcome = pick_outcome(row)
    if outcome == "A":
        return f"概率最大:{clean(row.get('team_a'))}胜"
    if outcome == "B":
        return f"概率最大:{clean(row.get('team_b'))}胜"
    if outcome == "D":
        return "概率最大:平"
    return ""


def brier_3way(row: pd.Series, outcome: str) -> float | None:
    probs = [to_float(row.get("prob_a_win")), to_float(row.get("prob_draw")), to_float(row.get("prob_b_win"))]
    if any(p is None for p in probs):
        return None
    target = [1.0 if outcome == "A" else 0.0, 1.0 if outcome == "D" else 0.0, 1.0 if outcome == "B" else 0.0]
    return sum((float(p) - t) ** 2 for p, t in zip(probs, target))


def over_under_result(row: pd.Series, score: tuple[int, int]) -> str:
    line = to_float(row.get("over_under_line")) or 2.5
    total = score[0] + score[1]
    if total > line:
        return "大"
    if total < line:
        return "小"
    return "走水"


def over_under_hit(row: pd.Series, score: tuple[int, int]) -> str:
    pick = clean(row.get("over_under_pick"))
    result = over_under_result(row, score)
    if not pick:
        return ""
    if result == "走水":
        return "走水"
    return "是" if result in pick else "否"


def parse_handicap_segment(row: pd.Series) -> tuple[str, float] | None:
    raw = clean(row.get("handicap_line"))
    if not raw:
        return None
    match = re.search(r"模型参考[:：]\s*([^；;]+)", raw)
    segment = match.group(1).strip() if match else raw
    team_a = clean(row.get("team_a"))
    team_b = clean(row.get("team_b"))

    selected = ""
    for team in (team_a, team_b):
        if team and team in segment:
            selected = team
            break
    if not selected:
        return None

    after_team = segment.split(selected, 1)[1] if selected in segment else segment
    line_match = re.search(r"[-+]?\d+(?:\.\d+)?", after_team)
    if not line_match:
        line_match = re.search(r"[-+]?\d+(?:\.\d+)?", segment)
    if not line_match:
        return None
    return selected, float(line_match.group(0))


def handicap_result(row: pd.Series, score: tuple[int, int]) -> str:
    parsed = parse_handicap_segment(row)
    if not parsed:
        return ""
    selected, line = parsed
    team_a = clean(row.get("team_a"))
    team_b = clean(row.get("team_b"))
    if selected == team_a:
        margin = score[0] - score[1]
    elif selected == team_b:
        margin = score[1] - score[0]
    else:
        return ""
    adjusted = margin + line
    if adjusted > 0:
        return "让胜"
    if adjusted < 0:
        return "让负"
    return "让平"


def handicap_hit(row: pd.Series, score: tuple[int, int]) -> str:
    pick = clean(row.get("handicap_win_draw_loss_pick"))
    result = handicap_result(row, score)
    if not pick or not result:
        return ""
    return "是" if result in pick else "否"


def favorite_side(row: pd.Series) -> str:
    favorite_cn = clean(row.get("favorite_team_cn"))
    team_a = clean(row.get("team_a"))
    team_b = clean(row.get("team_b"))
    if favorite_cn == team_a:
        return "A"
    if favorite_cn == team_b:
        return "B"

    favorite = clean(row.get("favorite_team"))
    canonical_a = clean(row.get("canonical_team_a"))
    canonical_b = clean(row.get("canonical_team_b"))
    if favorite and favorite == canonical_a:
        return "A"
    if favorite and favorite == canonical_b:
        return "B"

    parsed = parse_handicap_segment(row)
    if parsed:
        selected, _ = parsed
        if selected == team_a:
            return "A"
        if selected == team_b:
            return "B"

    prob_a = to_float(row.get("prob_a_win"))
    prob_b = to_float(row.get("prob_b_win"))
    if prob_a is not None and prob_b is not None:
        return "A" if prob_a >= prob_b else "B"
    return ""


def favorite_margin(row: pd.Series, score: tuple[int, int]) -> int | None:
    side = favorite_side(row)
    if side == "A":
        return score[0] - score[1]
    if side == "B":
        return score[1] - score[0]
    return None


def favorite_win_by_2_prob(row: pd.Series) -> float | None:
    for col in ("favorite_win_by_2_plus", "fused_spread_cover_prob"):
        value = to_float(row.get(col))
        if value is not None:
            return value
    return None


def yes_no(value: bool) -> str:
    return "是" if value else "否"


def evaluate_row(index: int, row: pd.Series) -> dict[str, Any] | None:
    score = parse_score(row.get("actual_score"))
    if not score:
        return None

    outcome = actual_outcome(score)
    pick = pick_outcome(row)
    main_score = parse_score(row.get("predicted_score"))
    secondary_scores = parse_secondary_scores(row.get("secondary_scores"))
    margin = favorite_margin(row, score)
    win2_prob = favorite_win_by_2_prob(row)
    win2_actual = None if margin is None else margin >= 2

    main_total_error = ""
    main_margin_error = ""
    if main_score:
        main_total_error = (main_score[0] + main_score[1]) - (score[0] + score[1])
        predicted_margin = main_score[0] - main_score[1]
        actual_margin = score[0] - score[1]
        main_margin_error = predicted_margin - actual_margin

    row_brier = brier_3way(row, outcome)
    margin_brier = ""
    win2_hit = ""
    if win2_prob is not None and win2_actual is not None:
        margin_brier = round((win2_prob - float(win2_actual)) ** 2, 4)
        win2_hit = yes_no((win2_prob >= 0.5) == bool(win2_actual))

    return {
        "row_index": index,
        "date": clean(row.get("date")),
        "match": clean(row.get("match")),
        "report_version": clean(row.get("report_version")),
        "actual_score": clean(row.get("actual_score")),
        "actual_outcome": {"A": f"{clean(row.get('team_a'))}胜", "D": "平", "B": f"{clean(row.get('team_b'))}胜"}[outcome],
        "win_draw_loss_pick": pick_label(row),
        "hit_1x2_eval": yes_no(pick == outcome) if pick else "",
        "predicted_score": clean(row.get("predicted_score")),
        "secondary_scores": clean(row.get("secondary_scores")),
        "hit_main_score_eval": yes_no(main_score == score) if main_score else "",
        "hit_secondary_score_eval": yes_no(score in secondary_scores) if secondary_scores else "",
        "over_under_pick": clean(row.get("over_under_pick")),
        "over_under_actual": over_under_result(row, score),
        "hit_over_under_eval": over_under_hit(row, score),
        "handicap_line": clean(row.get("handicap_line")),
        "handicap_pick": clean(row.get("handicap_win_draw_loss_pick")),
        "handicap_actual": handicap_result(row, score),
        "hit_handicap_eval": handicap_hit(row, score),
        "brier_3way_eval": round(row_brier, 4) if row_brier is not None else "",
        "score_margin_error_eval": main_margin_error,
        "total_goals_error_eval": main_total_error,
        "favorite_team_eval": {"A": clean(row.get("team_a")), "B": clean(row.get("team_b"))}.get(favorite_side(row), ""),
        "actual_favorite_margin_eval": margin if margin is not None else "",
        "favorite_win_by_2_plus_prob": win2_prob if win2_prob is not None else "",
        "actual_favorite_win_by_2_plus": yes_no(win2_actual) if win2_actual is not None else "",
        "hit_favorite_win_by_2_plus_eval": win2_hit,
        "margin_cluster_brier_eval": margin_brier,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ledger", default=str(DEFAULT_LEDGER), help="prediction_ledger.csv path")
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT), help="evaluation CSV output path")
    parser.add_argument(
        "--update-ledger",
        action="store_true",
        help="Fill completed-row evaluation fields back into the ledger",
    )
    args = parser.parse_args()

    ledger = Path(args.ledger)
    output = Path(args.output)
    df = pd.read_csv(ledger, dtype=str).fillna("")
    rows = [evaluated for idx, row in df.iterrows() if (evaluated := evaluate_row(idx, row)) is not None]
    output.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(output, index=False, encoding="utf-8")
    if args.update_ledger:
        for col in ("actual_favorite_margin", "hit_favorite_win_by_2_plus", "margin_cluster_brier"):
            if col not in df.columns:
                df[col] = ""
        for evaluated in rows:
            idx = int(evaluated["row_index"])
            df.loc[idx, "actual_favorite_margin"] = evaluated["actual_favorite_margin_eval"]
            df.loc[idx, "hit_favorite_win_by_2_plus"] = evaluated["hit_favorite_win_by_2_plus_eval"]
            df.loc[idx, "margin_cluster_brier"] = evaluated["margin_cluster_brier_eval"]

            if "hit_1x2" in df.columns and not clean(df.loc[idx, "hit_1x2"]):
                df.loc[idx, "hit_1x2"] = evaluated["hit_1x2_eval"]
            if "hit_score" in df.columns and not clean(df.loc[idx, "hit_score"]):
                if evaluated["hit_main_score_eval"] == "是":
                    df.loc[idx, "hit_score"] = "主比分命中"
                elif evaluated["hit_secondary_score_eval"] == "是":
                    df.loc[idx, "hit_score"] = "主比分未中；次选比分命中"
                elif evaluated["hit_main_score_eval"] or evaluated["hit_secondary_score_eval"]:
                    df.loc[idx, "hit_score"] = "否"
        df.to_csv(ledger, index=False, encoding="utf-8")
    print(f"evaluated {len(rows)} completed prediction rows -> {output}")
    if args.update_ledger:
        print(f"updated completed-row evaluation fields -> {ledger}")


if __name__ == "__main__":
    main()
