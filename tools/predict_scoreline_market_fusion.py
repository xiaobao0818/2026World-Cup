#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Predict 1X2, totals, handicap-aware scorelines, and win-margin clusters.

This is the executable companion to ``13_统计预测模型_v2.md`` section 5.4.
It intentionally keeps inputs explicit in a CSV so a pre-match run can be
audited after the result is known. Optional referee fields are accepted when
available; missing referee data is treated as neutral rather than guessed.
"""

from __future__ import annotations

import argparse
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import pandas as pd


MAX_GOALS = 10
SCORE_SELECTION_POLICY = "main_top1_secondary_directional_from_final_distribution"
BASE_REFEREE_YELLOW_CARDS = 4.2
BASE_REFEREE_RED_CARDS = 0.20
BASE_REFEREE_PENALTIES = 0.25
BASE_REFEREE_FOULS = 25.0


@dataclass(frozen=True)
class ModelParams:
    baseline_goals: float
    rho: float
    min_tau: float
    w_model: float
    w_market: float
    conformal90_min_probability: float
    confidence_caps: dict[str, str]
    confidence_calibration_note: str


@dataclass(frozen=True)
class RefereeAdjustment:
    lam_multiplier_a: float
    lam_multiplier_b: float
    total_goal_multiplier: float
    tail_multiplier: float
    strictness_index: float
    penalty_index: float
    red_card_index: float
    tempo_multiplier: float
    note: str


@dataclass(frozen=True)
class ScorelineTailAdjustment:
    dist: dict[tuple[int, int], float]
    favorite_goal_tail_signal: float
    elite_finisher_tail_signal: float
    underdog_transition_btts_signal: float
    favorite_3plus_multiplier: float
    favorite_4plus_multiplier: float
    btts_favorite_win_multiplier: float
    low_draw_score_multiplier: float
    note: str


def clean(value: object) -> str:
    if value is None:
        return ""
    try:
        if isinstance(value, float) and math.isnan(value):
            return ""
    except TypeError:
        pass
    text = str(value).strip()
    return "" if text.lower() == "nan" else text


def optional_float(value: object, default: float | None = None) -> float | None:
    text = clean(value)
    if not text:
        return default
    try:
        return float(text)
    except ValueError:
        return default


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def referee_adjustment(row: dict) -> RefereeAdjustment:
    """Translate referee profile inputs into small capped model multipliers."""

    status = clean(row.get("referee_status")).lower()
    if status in {"", "unknown", "missing", "not_available", "未核到"}:
        return RefereeAdjustment(1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, "no referee data")

    yellow = optional_float(row.get("referee_yellow_cards_per_match"))
    red = optional_float(row.get("referee_red_cards_per_match"))
    penalties = optional_float(row.get("referee_penalties_per_match"))
    fouls = optional_float(row.get("referee_fouls_per_match"))

    strictness = optional_float(row.get("referee_strictness_index"))
    if strictness is None:
        card_component = yellow / BASE_REFEREE_YELLOW_CARDS if yellow is not None else 1.0
        foul_component = fouls / BASE_REFEREE_FOULS if fouls is not None else 1.0
        strictness = 0.75 * card_component + 0.25 * foul_component
    strictness = clamp(strictness, 0.75, 1.35)

    penalty_index = optional_float(row.get("referee_penalty_index"))
    if penalty_index is None:
        penalty_index = penalties / BASE_REFEREE_PENALTIES if penalties is not None else 1.0
    penalty_index = clamp(penalty_index, 0.60, 1.60)

    red_index = optional_float(row.get("referee_red_card_index"))
    if red_index is None:
        red_index = red / BASE_REFEREE_RED_CARDS if red is not None else 1.0
    red_index = clamp(red_index, 0.50, 1.80)

    tempo_multiplier = optional_float(row.get("referee_tempo_multiplier"))
    if tempo_multiplier is None:
        tempo_multiplier = 1.0 - 0.030 * max(0.0, strictness - 1.0) + 0.012 * max(0.0, 1.0 - strictness)
    tempo_multiplier = clamp(tempo_multiplier, 0.970, 1.018)

    penalty_goal_multiplier = clamp(1.0 + 0.030 * (penalty_index - 1.0), 0.982, 1.030)
    red_goal_multiplier = clamp(1.0 + 0.012 * max(0.0, red_index - 1.0), 1.0, 1.010)
    total_goal_multiplier = clamp(tempo_multiplier * penalty_goal_multiplier * red_goal_multiplier, 0.965, 1.045)

    team_a_discipline = optional_float(row.get("team_a_discipline_risk"), 1.0) or 1.0
    team_b_discipline = optional_float(row.get("team_b_discipline_risk"), 1.0) or 1.0
    discipline_gap = clamp((team_a_discipline - team_b_discipline) * max(0.0, strictness - 1.0) * 0.030, -0.035, 0.035)

    lam_multiplier_a = clamp(total_goal_multiplier * (1.0 - discipline_gap), 0.940, 1.060)
    lam_multiplier_b = clamp(total_goal_multiplier * (1.0 + discipline_gap), 0.940, 1.060)
    tail_multiplier = optional_float(row.get("referee_tail_multiplier"))
    if tail_multiplier is None:
        tail_multiplier = 1.0 + 0.18 * max(0.0, red_index - 1.0) + 0.08 * max(0.0, strictness - 1.0)
    tail_multiplier = clamp(tail_multiplier, 0.85, 1.25)

    note = (
        f"strict={strictness:.2f}; penalty={penalty_index:.2f}; red={red_index:.2f}; "
        f"tempo={tempo_multiplier:.3f}; discipline_gap={discipline_gap:.3f}"
    )
    return RefereeAdjustment(
        lam_multiplier_a=lam_multiplier_a,
        lam_multiplier_b=lam_multiplier_b,
        total_goal_multiplier=total_goal_multiplier,
        tail_multiplier=tail_multiplier,
        strictness_index=strictness,
        penalty_index=penalty_index,
        red_card_index=red_index,
        tempo_multiplier=tempo_multiplier,
        note=note,
    )


def american_prob(odds: float) -> float:
    odds = float(odds)
    if odds < 0:
        return -odds / (-odds + 100.0)
    return 100.0 / (odds + 100.0)


def devig(*odds: float) -> list[float]:
    probs = [american_prob(float(o)) for o in odds]
    total = sum(probs)
    return [p / total for p in probs]


def poisson(k: int, lam: float) -> float:
    return math.exp(-lam) * (lam**k) / math.factorial(k)


def dixon_coles_dist(lam_a: float, lam_b: float, rho: float, min_tau: float) -> dict[tuple[int, int], float]:
    dist: dict[tuple[int, int], float] = {}
    total = 0.0
    for x in range(MAX_GOALS + 1):
        for y in range(MAX_GOALS + 1):
            tau = 1.0
            if x == 0 and y == 0:
                tau = 1.0 - lam_a * lam_b * rho
            elif x == 0 and y == 1:
                tau = 1.0 + lam_a * rho
            elif x == 1 and y == 0:
                tau = 1.0 + lam_b * rho
            elif x == 1 and y == 1:
                tau = 1.0 - rho
            tau = max(tau, min_tau)
            p = poisson(x, lam_a) * poisson(y, lam_b) * tau
            dist[(x, y)] = p
            total += p
    return {score: p / total for score, p in dist.items()}


def normalize_dist(dist: dict[tuple[int, int], float]) -> dict[tuple[int, int], float]:
    total = sum(dist.values())
    if total <= 0:
        return dist
    return {score: p / total for score, p in dist.items()}


def shifted_dist(
    lam_a: float,
    lam_b: float,
    params: ModelParams,
    shift_a: int = 0,
    shift_b: int = 0,
) -> dict[tuple[int, int], float]:
    base = dixon_coles_dist(lam_a, lam_b, params.rho, params.min_tau)
    shifted: dict[tuple[int, int], float] = {}
    for (x, y), p in base.items():
        score = (min(MAX_GOALS, x + shift_a), min(MAX_GOALS, y + shift_b))
        shifted[score] = shifted.get(score, 0.0) + p
    return normalize_dist(shifted)


def scenario_weighted_dist(
    lam_a: float,
    lam_b: float,
    params: ModelParams,
    total_line: float = 2.5,
    tail_multiplier: float = 1.0,
) -> tuple[dict[tuple[int, int], float], list[float], float, float, float]:
    share_a = lam_a / (lam_a + lam_b)
    tail_weight = 0.04 * clamp(tail_multiplier, 0.85, 1.25)
    scenarios = [
        (0.64, lam_a, lam_b, 0, 0),
        (0.28 * share_a, lam_a * 0.75, lam_b * 0.95, 1, 0),
        (0.28 * (1.0 - share_a), lam_a * 0.95, lam_b * 0.75, 0, 1),
        (tail_weight, lam_a * 0.65, lam_b * 1.20, 0, 0),
        (tail_weight, lam_a * 1.20, lam_b * 0.65, 0, 0),
    ]
    total_weight = sum(w for w, _, _, _, _ in scenarios)
    combined: dict[tuple[int, int], float] = {}
    for weight, la, lb, shift_a, shift_b in scenarios:
        dist = shifted_dist(la, lb, params, shift_a=shift_a, shift_b=shift_b)
        w = weight / total_weight
        for score, p in dist.items():
            combined[score] = combined.get(score, 0.0) + w * p
    combined = normalize_dist(combined)
    metrics = score_metrics(combined, total_line=total_line)
    return (
        combined,
        [metrics["prob_a_win"], metrics["prob_draw"], metrics["prob_b_win"]],
        metrics["p_over_line"],
        metrics["p_under_line"],
        metrics["p_btts_yes"],
    )


def score_metrics(
    dist: dict[tuple[int, int], float],
    favorite_is_a: bool | None = None,
    total_line: float = 2.5,
) -> dict[str, float]:
    metrics = {
        "prob_a_win": sum(p for (x, y), p in dist.items() if x > y),
        "prob_draw": sum(p for (x, y), p in dist.items() if x == y),
        "prob_b_win": sum(p for (x, y), p in dist.items() if x < y),
        "p_over25": sum(p for (x, y), p in dist.items() if x + y > 2.5),
        "p_under25": sum(p for (x, y), p in dist.items() if x + y <= 2.5),
        "p_over_line": sum(p for (x, y), p in dist.items() if x + y > total_line),
        "p_under_line": sum(p for (x, y), p in dist.items() if x + y <= total_line),
        "p_btts_yes": sum(p for (x, y), p in dist.items() if x > 0 and y > 0),
    }
    if favorite_is_a is not None:
        margins = []
        for (x, y), p in dist.items():
            margin = x - y if favorite_is_a else y - x
            margins.append((margin, p))
        metrics.update(
            {
                "favorite_win_by_1": sum(p for margin, p in margins if margin == 1),
                "favorite_win_by_2_plus": sum(p for margin, p in margins if margin >= 2),
                "favorite_win_by_3_plus": sum(p for margin, p in margins if margin >= 3),
                "favorite_cover_minus15": sum(p for margin, p in margins if margin >= 2),
            }
        )
    return metrics


def scenario_weighted(lam_a: float, lam_b: float, params: ModelParams) -> tuple[list[float], float, float, float]:
    _, model_wdl, over, under, btts = scenario_weighted_dist(lam_a, lam_b, params)
    return model_wdl, over, under, btts


def scoreline_tail_adjustment(
    row: dict,
    dist: dict[tuple[int, int], float],
    favorite_is_a: bool,
    market_wdl: list[float],
    market_over: float,
    market_cover: float,
) -> ScorelineTailAdjustment:
    """Reweight score cells for audited high-goal favorite tails.

    This is not a veto or forced big-win rule. It changes the base score matrix
    before IPF, so final 1X2, total-goals, and spread constraints are still
    enforced by the observed market/model targets.
    """

    explicit_favorite_signal = optional_float(row.get("favorite_goal_tail_signal"))
    if explicit_favorite_signal is None:
        market_favorite_prob = market_wdl[0] if favorite_is_a else market_wdl[2]
        over_signal = clamp((market_over - 0.52) / 0.18, 0.0, 1.0)
        cover_signal = clamp((market_cover - 0.50) / 0.18, 0.0, 1.0) if market_cover == market_cover else 0.0
        favorite_signal = clamp((market_favorite_prob - 0.62) / 0.20, 0.0, 1.0)
        favorite_goal_tail_signal = clamp(
            0.50 * over_signal + 0.30 * cover_signal + 0.20 * favorite_signal,
            0.0,
            1.0,
        )
    else:
        favorite_goal_tail_signal = clamp(explicit_favorite_signal, 0.0, 1.0)

    elite_finisher_tail_signal = clamp(optional_float(row.get("elite_finisher_tail_signal"), 0.0) or 0.0, 0.0, 1.0)
    underdog_transition_btts_signal = clamp(
        optional_float(row.get("underdog_transition_btts_signal"), 0.0) or 0.0,
        0.0,
        1.0,
    )

    favorite_3plus_multiplier = optional_float(row.get("favorite_3plus_tail_multiplier"))
    if favorite_3plus_multiplier is None:
        favorite_3plus_multiplier = 1.0 + 0.22 * favorite_goal_tail_signal + 0.18 * elite_finisher_tail_signal
    favorite_3plus_multiplier = clamp(favorite_3plus_multiplier, 0.75, 1.55)

    favorite_4plus_multiplier = optional_float(row.get("favorite_4plus_tail_multiplier"))
    if favorite_4plus_multiplier is None:
        favorite_4plus_multiplier = 1.0 + 0.10 * favorite_goal_tail_signal + 0.12 * elite_finisher_tail_signal
    favorite_4plus_multiplier = clamp(favorite_4plus_multiplier, 0.75, 1.70)

    btts_favorite_win_multiplier = optional_float(row.get("btts_favorite_win_tail_multiplier"))
    if btts_favorite_win_multiplier is None:
        btts_favorite_win_multiplier = 1.0 + 0.16 * underdog_transition_btts_signal
    btts_favorite_win_multiplier = clamp(btts_favorite_win_multiplier, 0.75, 1.45)

    low_draw_score_multiplier = optional_float(row.get("low_draw_score_multiplier"))
    if low_draw_score_multiplier is None:
        low_draw_score_multiplier = 1.0 - 0.18 * favorite_goal_tail_signal
    low_draw_score_multiplier = clamp(low_draw_score_multiplier, 0.60, 1.15)

    adjusted: dict[tuple[int, int], float] = {}
    for (x, y), p in dist.items():
        favorite_goals = x if favorite_is_a else y
        underdog_goals = y if favorite_is_a else x
        favorite_margin = favorite_goals - underdog_goals
        multiplier = 1.0
        if favorite_margin > 0 and favorite_goals >= 3:
            multiplier *= favorite_3plus_multiplier
        if favorite_margin > 0 and favorite_goals >= 4:
            multiplier *= favorite_4plus_multiplier
        if favorite_margin > 0 and underdog_goals >= 1:
            multiplier *= btts_favorite_win_multiplier
        if x == y and x <= 1:
            multiplier *= low_draw_score_multiplier
        adjusted[(x, y)] = p * multiplier

    note = (
        f"favorite_tail_signal={favorite_goal_tail_signal:.3f}; "
        f"elite_finisher_signal={elite_finisher_tail_signal:.3f}; "
        f"underdog_btts_signal={underdog_transition_btts_signal:.3f}; "
        f"fav3x={favorite_3plus_multiplier:.3f}; fav4x={favorite_4plus_multiplier:.3f}; "
        f"btts_fav_win_x={btts_favorite_win_multiplier:.3f}; "
        f"low_draw_x={low_draw_score_multiplier:.3f}"
    )
    return ScorelineTailAdjustment(
        dist=normalize_dist(adjusted),
        favorite_goal_tail_signal=round(favorite_goal_tail_signal, 4),
        elite_finisher_tail_signal=round(elite_finisher_tail_signal, 4),
        underdog_transition_btts_signal=round(underdog_transition_btts_signal, 4),
        favorite_3plus_multiplier=round(favorite_3plus_multiplier, 4),
        favorite_4plus_multiplier=round(favorite_4plus_multiplier, 4),
        btts_favorite_win_multiplier=round(btts_favorite_win_multiplier, 4),
        low_draw_score_multiplier=round(low_draw_score_multiplier, 4),
        note=note,
    )


def apply_binary_constraint(
    dist: dict[tuple[int, int], float],
    condition: Callable[[int, int], bool],
    target: float,
) -> dict[tuple[int, int], float]:
    current = sum(p for (x, y), p in dist.items() if condition(x, y))
    if target <= 0:
        adjusted = {
            (x, y): (0.0 if condition(x, y) else p)
            for (x, y), p in dist.items()
        }
        return normalize_dist(adjusted)
    if target >= 1:
        adjusted = {
            (x, y): (p if condition(x, y) else 0.0)
            for (x, y), p in dist.items()
        }
        return normalize_dist(adjusted)
    if current <= 0 or current >= 1:
        return dist
    ratio = (target * (1.0 - current)) / (current * (1.0 - target))
    adjusted = {
        (x, y): (p * ratio if condition(x, y) else p)
        for (x, y), p in dist.items()
    }
    return normalize_dist(adjusted)


def ipf_reweight(
    base: dict[tuple[int, int], float],
    target_a_win: float,
    target_draw: float,
    target_b_win: float,
    target_over_line: float,
    total_line: float = 2.5,
    cover_condition: Callable[[int, int], bool] | None = None,
    target_cover: float | None = None,
    iterations: int = 120,
) -> dict[tuple[int, int], float]:
    dist = dict(base)
    constraints: list[tuple[Callable[[int, int], bool], float]] = [
        (lambda x, y: x > y, target_a_win),
        (lambda x, y: x == y, target_draw),
        (lambda x, y: x < y, target_b_win),
        (lambda x, y, line=total_line: x + y > line, target_over_line),
    ]
    if cover_condition is not None and target_cover is not None:
        constraints.append((cover_condition, target_cover))
    for _ in range(iterations):
        for condition, target in constraints:
            dist = apply_binary_constraint(dist, condition, target)
    return dist


def top_scores(dist: dict[tuple[int, int], float], n: int = 8) -> list[tuple[tuple[int, int], float]]:
    return sorted(dist.items(), key=lambda item: item[1], reverse=True)[:n]


def score_text(score: tuple[int, int]) -> str:
    return f"{score[0]}-{score[1]}"


def top_scores_text(dist: dict[tuple[int, int], float], n: int = 5) -> str:
    return ";".join(f"{score_text(score)} {p * 100:.1f}%" for score, p in top_scores(dist, n))


def score_outcome_index(score: tuple[int, int]) -> int:
    if score[0] > score[1]:
        return 0
    if score[0] == score[1]:
        return 1
    return 2


def favorite_margin_from_score(score: tuple[int, int], favorite_is_a: bool) -> int:
    return score[0] - score[1] if favorite_is_a else score[1] - score[0]


def directional_secondary_scores(
    dist: dict[tuple[int, int], float],
    main_score: tuple[int, int],
    pick_idx: int,
    final_wdl: list[float],
    favorite_is_a: bool,
    final_metrics: dict[str, float],
    candidate_count: int = 18,
) -> tuple[list[tuple[int, int]], str, str]:
    """Select secondary scores as directional scenario coverage.

    The main score remains the highest-probability cell. The two secondary
    scores are not a pure global Top2 after the main score; they are fallback
    scenarios that should mostly follow the model's 1X2 direction when that
    direction has a meaningful probability edge.
    """

    ordered = [(score, p) for score, p in top_scores(dist, candidate_count) if score != main_score]
    if not ordered:
        return [], "no secondary candidates", ""

    sorted_wdl = sorted(final_wdl, reverse=True)
    wdl_margin = sorted_wdl[0] - sorted_wdl[1] if len(sorted_wdl) > 1 else sorted_wdl[0]
    direction_required = wdl_margin >= 0.08
    direction_preferred = wdl_margin >= 0.04
    favorite_idx = 0 if favorite_is_a else 2
    win1 = final_metrics.get("favorite_win_by_1", 0.0)
    win2 = final_metrics.get("favorite_win_by_2_plus", 0.0)
    win3 = final_metrics.get("favorite_win_by_3_plus", 0.0)
    cover_secondary_required = pick_idx == favorite_idx and win2 >= 0.35

    utility_rows: list[tuple[tuple[int, int], float, float, int, float]] = []
    for score, probability in ordered:
        outcome_idx = score_outcome_index(score)
        multiplier = 1.0
        if outcome_idx == pick_idx:
            multiplier *= 1.35 if direction_required else (1.18 if direction_preferred else 1.05)
        else:
            multiplier *= 0.58 if direction_required else (0.78 if direction_preferred else 0.92)

        if pick_idx == favorite_idx and outcome_idx == pick_idx:
            margin = favorite_margin_from_score(score, favorite_is_a)
            if win2 >= 0.35 and margin >= 2:
                multiplier *= 1.12
            if win2 >= win1 + 0.05 and margin == 1:
                multiplier *= 0.94
            if win3 >= 0.13 and margin >= 3:
                multiplier *= 1.08

        utility_rows.append((score, probability, probability * multiplier, outcome_idx, multiplier))

    utility_rows.sort(key=lambda item: item[2], reverse=True)
    direction_rows = [item for item in utility_rows if item[3] == pick_idx]
    selected: list[tuple[int, int]] = []

    if direction_preferred and direction_rows:
        selected.append(direction_rows[0][0])

    if cover_secondary_required and not any(favorite_margin_from_score(score, favorite_is_a) >= 2 for score in selected):
        cover_rows = [
            item for item in direction_rows
            if favorite_margin_from_score(item[0], favorite_is_a) >= 2 and item[0] not in selected
        ]
        if cover_rows:
            selected.append(cover_rows[0][0])

    for score, _, _, outcome_idx, _ in utility_rows:
        if len(selected) >= 2:
            break
        if score in selected:
            continue
        selected_direction_count = sum(1 for selected_score in selected if score_outcome_index(selected_score) == pick_idx)
        if direction_required and outcome_idx != pick_idx and len(direction_rows) >= 2 and selected_direction_count < 2:
            continue
        selected.append(score)

    if len(selected) < 2:
        for score, _ in ordered:
            if len(selected) >= 2:
                break
            if score not in selected:
                selected.append(score)

    audit = ";".join(
        f"{score_text(score)} p={probability * 100:.1f}% u={utility * 100:.1f}% x={multiplier:.2f}"
        for score, probability, utility, _, multiplier in utility_rows[:8]
    )
    note = (
        f"wdl_margin={wdl_margin:.3f}; direction_required={direction_required}; "
        f"direction_preferred={direction_preferred}; favorite_win_by_1={win1:.3f}; "
        f"favorite_win_by_2_plus={win2:.3f}; favorite_win_by_3_plus={win3:.3f}; "
        f"cover_secondary_required={cover_secondary_required}"
    )
    return selected[:2], note, audit


def pct_view(value: float) -> str:
    return f"{round(value * 100):.0f}%"


GRADE_ORDER = ["D", "C", "C+", "B-", "B", "B+", "A"]
GRADE_RANK = {grade: idx for idx, grade in enumerate(GRADE_ORDER)}


def cap_grade(grade: str, cap: str) -> str:
    if grade not in GRADE_RANK or cap not in GRADE_RANK:
        return grade
    return grade if GRADE_RANK[grade] <= GRADE_RANK[cap] else cap


def load_confidence_caps(model_dir: Path) -> tuple[dict[str, str], str]:
    path = model_dir / "confidence_calibration_latest.csv"
    if not path.exists():
        return {}, "no confidence calibration file"

    calibration = pd.read_csv(path).fillna("")
    usable = calibration.loc[pd.to_numeric(calibration.get("n_1x2", 0), errors="coerce").fillna(0) > 0].copy()
    if usable.empty:
        return {}, "confidence calibration has no evaluated 1X2 samples"

    usable["n_1x2_num"] = pd.to_numeric(usable["n_1x2"], errors="coerce").fillna(0)
    usable["hit_1x2_rate_num"] = pd.to_numeric(usable["hit_1x2_rate"], errors="coerce")
    total_n = int(usable["n_1x2_num"].sum())
    caps: dict[str, str] = {}

    high = usable.loc[usable["confidence"].isin(["A", "B+", "B", "B-"])]
    high_n = int(high["n_1x2_num"].sum())
    high_hit = (
        float((high["n_1x2_num"] * high["hit_1x2_rate_num"]).sum() / high_n)
        if high_n
        else None
    )
    if total_n >= 8 and high_n >= 4 and high_hit is not None and high_hit < 0.55:
        caps.update({"A": "B-", "B+": "B-", "B": "B-", "B-": "B-"})

    for _, row in usable.iterrows():
        grade = str(row["confidence"]).strip()
        n = int(row["n_1x2_num"])
        hit = row["hit_1x2_rate_num"]
        if grade in {"A", "B+", "B"} and n >= 3 and pd.notna(hit) and float(hit) < 0.60:
            caps[grade] = "B-"

    note = (
        f"confidence_calibration_latest.csv total_n={total_n}; "
        f"high_conf_n={high_n}; high_conf_hit={high_hit:.3f}" if high_hit is not None
        else f"confidence_calibration_latest.csv total_n={total_n}; high_conf_n={high_n}"
    )
    return caps, note


def confidence_grade(
    final_wdl: list[float],
    model_wdl: list[float],
    market_wdl: list[float],
    final_over_line: float,
    tops: list[tuple[tuple[int, int], float]],
    conformal: str,
    scoreline_constraint_applied: bool,
    model_cover: float,
    market_cover: float,
    confidence_caps: dict[str, str] | None = None,
    calibration_note: str = "",
) -> tuple[float, str, str]:
    ordered = sorted(final_wdl, reverse=True)
    pmax = ordered[0]
    margin = ordered[0] - ordered[1]
    entropy = -sum(p * math.log(max(p, 1e-12)) for p in final_wdl) / math.log(3)
    certainty = 1.0 - entropy
    total_edge = abs(final_over_line - 0.5)
    model_market_gap = max(abs(model_wdl[i] - market_wdl[i]) for i in range(3))
    score_gap = tops[0][1] - tops[1][1] if len(tops) > 1 else tops[0][1]
    conformal_size = len([part for part in conformal.split("、") if part])

    score = 15.0 + 100.0 * (
        0.55 * pmax
        + 0.25 * margin
        + 0.10 * total_edge
        + 0.10 * certainty
    )
    if conformal_size > 1:
        score -= 4.0 * (conformal_size - 1)
    if model_market_gap > 0.10:
        score -= min(12.0, (model_market_gap - 0.10) * 55.0)
    if score_gap < 0.025:
        score -= 3.0
    if scoreline_constraint_applied and model_cover == model_cover and market_cover == market_cover:
        cover_gap = abs(model_cover - market_cover)
        if cover_gap > 0.20:
            score -= min(10.0, (cover_gap - 0.20) * 35.0)

    if score >= 74:
        raw_grade = "A"
    elif score >= 66:
        raw_grade = "B+"
    elif score >= 58:
        raw_grade = "B"
    elif score >= 50:
        raw_grade = "B-"
    elif score >= 40:
        raw_grade = "C+"
    elif score >= 30:
        raw_grade = "C"
    else:
        raw_grade = "D"

    grade = raw_grade
    if confidence_caps:
        grade = cap_grade(raw_grade, confidence_caps.get(raw_grade, raw_grade))

    reason = (
        f"pmax={pmax:.3f}; margin={margin:.3f}; total_edge={total_edge:.3f}; "
        f"model_market_gap={model_market_gap:.3f}; top_score_gap={score_gap:.3f}; "
        f"conformal_size={conformal_size}"
    )
    if grade != raw_grade:
        reason += f"; raw_confidence={raw_grade}; calibrated_cap={grade}"
    if calibration_note:
        reason += f"; {calibration_note}"
    return round(score, 1), grade, reason


def load_params(model_dir: Path) -> ModelParams:
    dc = pd.read_csv(model_dir / "dixon_coles_rho.csv").set_index("parameter")["value"].to_dict()
    weights = pd.read_csv(model_dir / "market_fusion_weights.csv").set_index("parameter")["value"].to_dict()
    conformal = pd.read_csv(model_dir / "conformal_band.csv")
    conf90 = float(conformal.loc[conformal["confidence_pct"].eq(90), "prediction_set_min_probability"].iloc[0])
    confidence_caps, confidence_calibration_note = load_confidence_caps(model_dir)
    return ModelParams(
        baseline_goals=float(dc["baseline_goals"]),
        rho=float(dc["rho"]),
        min_tau=float(dc["min_dc_tau"]),
        w_model=float(weights["w_model"]),
        w_market=float(weights["w_market"]),
        conformal90_min_probability=conf90,
        confidence_caps=confidence_caps,
        confidence_calibration_note=confidence_calibration_note,
    )


def handicap_pick_from_score(score: tuple[int, int], favorite_is_a: bool) -> str:
    margin = score[0] - score[1] if favorite_is_a else score[1] - score[0]
    adjusted = margin - 1
    if adjusted > 0:
        return "让胜"
    if adjusted == 0:
        return "让平"
    return "让负"


def handicap_probabilities_from_dist(dist: dict[tuple[int, int], float], favorite_is_a: bool) -> dict[str, float]:
    probs = {"让胜": 0.0, "让平": 0.0, "让负": 0.0}
    for (x, y), p in dist.items():
        margin = x - y if favorite_is_a else y - x
        if margin >= 2:
            probs["让胜"] += p
        elif margin == 1:
            probs["让平"] += p
        else:
            probs["让负"] += p
    return probs


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="Input CSV with match, odds, factor multipliers")
    parser.add_argument("--output", required=True, help="Output CSV path")
    parser.add_argument("--model-dir", default="data/model", help="Directory containing model parameter CSV files")
    args = parser.parse_args()

    model_dir = Path(args.model_dir)
    params = load_params(model_dir)
    teams = pd.read_csv(model_dir / "team_alpha_delta.csv").set_index("team")
    rows = []

    for row in pd.read_csv(args.input).to_dict("records"):
        team_a = row["team_a"]
        team_b = row["team_b"]
        alpha_a = float(teams.loc[team_a, "alpha"])
        delta_a = float(teams.loc[team_a, "delta"])
        alpha_b = float(teams.loc[team_b, "alpha"])
        delta_b = float(teams.loc[team_b, "delta"])
        loc_a = float(row.get("location_log_a", 0.0) or 0.0)
        loc_b = float(row.get("location_log_b", 0.0) or 0.0)
        factor_a = float(row.get("factor_multiplier_a", 1.0) or 1.0)
        factor_b = float(row.get("factor_multiplier_b", 1.0) or 1.0)
        referee = referee_adjustment(row)

        lam_a_raw = params.baseline_goals * math.exp(alpha_a + delta_b + loc_a)
        lam_b_raw = params.baseline_goals * math.exp(alpha_b + delta_a + loc_b)
        lam_a = lam_a_raw * factor_a * referee.lam_multiplier_a
        lam_b = lam_b_raw * factor_b * referee.lam_multiplier_b

        total_line = float(row["over_under_line"])
        base_dist = dixon_coles_dist(lam_a, lam_b, params.rho, params.min_tau)
        scenario_dist, model_wdl, model_over, model_under, model_btts = scenario_weighted_dist(
            lam_a, lam_b, params, total_line=total_line, tail_multiplier=referee.tail_multiplier
        )
        market_wdl = devig(row["moneyline_a"], row["moneyline_draw"], row["moneyline_b"])
        market_ou = devig(row["over_odds"], row["under_odds"])

        final_wdl = [
            params.w_model * model_wdl[i] + params.w_market * market_wdl[i]
            for i in range(3)
        ]
        wdl_total = sum(final_wdl)
        final_wdl = [p / wdl_total for p in final_wdl]
        final_over = params.w_model * model_over + params.w_market * market_ou[0]

        favorite_team = row.get("spread_team") or (team_a if final_wdl[0] >= final_wdl[2] else team_b)
        favorite_is_a = favorite_team == team_a
        scoreline_constraint_applied = False
        market_cover = float("nan")
        model_cover = float("nan")
        final_cover = float("nan")
        cover_condition = None

        spread_line = float(row.get("spread_line", 0.0) or 0.0)
        if abs(spread_line) >= 1.5 and row.get("spread_favorite_odds") == row.get("spread_favorite_odds"):
            market_cover = devig(row["spread_favorite_odds"], row["spread_underdog_odds"])[0]
            cover_condition = (lambda x, y, fav_a=favorite_is_a: (x - y if fav_a else y - x) >= abs(spread_line))
            model_cover = sum(p for (x, y), p in scenario_dist.items() if cover_condition(x, y))
            final_cover = params.w_model * model_cover + params.w_market * market_cover
            scoreline_constraint_applied = True

        tail_adjustment = scoreline_tail_adjustment(
            row=row,
            dist=scenario_dist,
            favorite_is_a=favorite_is_a,
            market_wdl=market_wdl,
            market_over=market_ou[0],
            market_cover=market_cover,
        )

        final_dist = ipf_reweight(
            tail_adjustment.dist,
            target_a_win=final_wdl[0],
            target_draw=final_wdl[1],
            target_b_win=final_wdl[2],
            target_over_line=final_over,
            total_line=total_line,
            cover_condition=cover_condition,
            target_cover=final_cover if scoreline_constraint_applied else None,
        )
        final_metrics = score_metrics(final_dist, favorite_is_a=favorite_is_a, total_line=total_line)
        handicap_probs = handicap_probabilities_from_dist(final_dist, favorite_is_a)
        handicap_pick = max(handicap_probs, key=lambda key: handicap_probs[key])
        tops = top_scores(final_dist, 8)
        main_score = tops[0][0]

        labels = [f"{row['team_a_cn']}胜", "平", f"{row['team_b_cn']}胜"]
        pick_idx = max(range(3), key=lambda i: final_wdl[i])
        second_scores, secondary_note, secondary_audit = directional_secondary_scores(
            dist=final_dist,
            main_score=main_score,
            pick_idx=pick_idx,
            final_wdl=final_wdl,
            favorite_is_a=favorite_is_a,
            final_metrics=final_metrics,
        )
        favorite_cn = row["team_a_cn"] if favorite_is_a else row["team_b_cn"]
        handicap_line = f"模型参考：{favorite_cn} -1；市场参考：DK {row.get('spread_display', '')}".strip()
        over_under_pick = "大" if final_over >= 0.5 else "小"
        btts_no = 1.0 - final_metrics["p_btts_yes"]
        btts_view = f"{'是' if final_metrics['p_btts_yes'] >= 0.5 else '否'}，约{pct_view(max(final_metrics['p_btts_yes'], btts_no))}"
        conformal = "、".join(labels[i] for i, p in enumerate(model_wdl) if p >= params.conformal90_min_probability)
        confidence_score, confidence, confidence_reason = confidence_grade(
            final_wdl=final_wdl,
            model_wdl=model_wdl,
            market_wdl=market_wdl,
            final_over_line=final_over,
            tops=tops,
            conformal=conformal,
            scoreline_constraint_applied=scoreline_constraint_applied,
            model_cover=model_cover,
            market_cover=market_cover,
            confidence_caps=params.confidence_caps,
            calibration_note=params.confidence_calibration_note,
        )

        rows.append(
            {
                **row,
                "referee_name": row.get("referee_name", ""),
                "referee_status": row.get("referee_status", ""),
                "referee_source": row.get("referee_source", ""),
                "referee_yellow_cards_per_match": row.get("referee_yellow_cards_per_match", ""),
                "referee_red_cards_per_match": row.get("referee_red_cards_per_match", ""),
                "referee_penalties_per_match": row.get("referee_penalties_per_match", ""),
                "referee_fouls_per_match": row.get("referee_fouls_per_match", ""),
                "team_a_discipline_risk": row.get("team_a_discipline_risk", ""),
                "team_b_discipline_risk": row.get("team_b_discipline_risk", ""),
                "referee_strictness_index": round(referee.strictness_index, 4),
                "referee_penalty_index": round(referee.penalty_index, 4),
                "referee_red_card_index": round(referee.red_card_index, 4),
                "referee_tempo_multiplier": round(referee.tempo_multiplier, 4),
                "referee_goal_multiplier": round(referee.total_goal_multiplier, 4),
                "referee_tail_multiplier": round(referee.tail_multiplier, 4),
                "referee_lam_multiplier_a": round(referee.lam_multiplier_a, 4),
                "referee_lam_multiplier_b": round(referee.lam_multiplier_b, 4),
                "referee_adjustment_note": referee.note,
                "favorite_goal_tail_signal": tail_adjustment.favorite_goal_tail_signal,
                "elite_finisher_tail_signal": tail_adjustment.elite_finisher_tail_signal,
                "underdog_transition_btts_signal": tail_adjustment.underdog_transition_btts_signal,
                "favorite_3plus_tail_multiplier": tail_adjustment.favorite_3plus_multiplier,
                "favorite_4plus_tail_multiplier": tail_adjustment.favorite_4plus_multiplier,
                "btts_favorite_win_tail_multiplier": tail_adjustment.btts_favorite_win_multiplier,
                "low_draw_score_multiplier": tail_adjustment.low_draw_score_multiplier,
                "scoreline_tail_adjustment_note": tail_adjustment.note,
                "lam_a_raw": round(lam_a_raw, 4),
                "lam_b_raw": round(lam_b_raw, 4),
                "lam_a": round(lam_a, 4),
                "lam_b": round(lam_b, 4),
                "rho": params.rho,
                "w_model": params.w_model,
                "w_market": params.w_market,
                "model_prob_a": round(model_wdl[0], 4),
                "model_prob_draw": round(model_wdl[1], 4),
                "model_prob_b": round(model_wdl[2], 4),
                "market_prob_a": round(market_wdl[0], 4),
                "market_prob_draw": round(market_wdl[1], 4),
                "market_prob_b": round(market_wdl[2], 4),
                "prob_a_win": round(final_wdl[0], 4),
                "prob_draw": round(final_wdl[1], 4),
                "prob_b_win": round(final_wdl[2], 4),
                "favorite_team": favorite_team,
                "favorite_team_cn": favorite_cn,
                "win_draw_loss_pick": labels[pick_idx],
                "handicap_line": handicap_line,
                "handicap_win_draw_loss_pick": handicap_pick,
                "handicap_prob_win": round(handicap_probs["让胜"], 4),
                "handicap_prob_draw": round(handicap_probs["让平"], 4),
                "handicap_prob_loss": round(handicap_probs["让负"], 4),
                "handicap_pick_from_main_score": handicap_pick_from_score(main_score, favorite_is_a),
                "over_under_line": float(row["over_under_line"]),
                "over_under_pick": over_under_pick,
                "predicted_score": score_text(main_score),
                "secondary_scores": ";".join(score_text(score) for score in second_scores),
                "total_goals_view": f"{over_under_pick}{row['over_under_line']} {pct_view(max(final_over, 1.0 - final_over))}",
                "btts_view": btts_view,
                "dc_top_scores": top_scores_text(final_dist),
                "p_over_line": round(final_over, 4),
                "p_under_line": round(1.0 - final_over, 4),
                "p_over25": round(final_metrics["p_over25"], 4),
                "p_under25": round(final_metrics["p_under25"], 4),
                "p_btts_yes": round(final_metrics["p_btts_yes"], 4),
                "conformal_90_set": conformal,
                "confidence_score": confidence_score,
                "confidence": confidence,
                "confidence_reason": confidence_reason,
                "scoreline_constraint_applied": scoreline_constraint_applied,
                "scoreline_base_distribution": "scenario_mixture_dixon_coles",
                "scoreline_selection_policy": SCORE_SELECTION_POLICY,
                "secondary_score_selection_note": secondary_note,
                "secondary_score_audit_candidates": secondary_audit,
                "big_win_veto_applied": False,
                "market_spread_cover_prob": round(market_cover, 4) if market_cover == market_cover else "",
                "model_spread_cover_prob": round(model_cover, 4) if model_cover == model_cover else "",
                "fused_spread_cover_prob": round(final_cover, 4) if final_cover == final_cover else "",
                "favorite_win_by_1": round(final_metrics["favorite_win_by_1"], 4),
                "favorite_win_by_2_plus": round(final_metrics["favorite_win_by_2_plus"], 4),
                "favorite_win_by_3_plus": round(final_metrics["favorite_win_by_3_plus"], 4),
            }
        )

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(output, index=False, encoding="utf-8")


if __name__ == "__main__":
    main()
