#!/usr/bin/env python3
"""Widen prediction_ledger.csv with model audit columns without dropping rows."""

from __future__ import annotations

import csv
from pathlib import Path

PROJECT = Path("/Users/zhangxiaobao/Desktop/世界杯")
LEDGER = PROJECT / "data" / "prediction_ledger.csv"

AUDIT_COLUMNS = [
    "model_version",
    "canonical_team_a",
    "canonical_team_b",
    "lam_a",
    "lam_b",
    "rho",
    "w_model",
    "w_market",
    "model_prob_a",
    "model_prob_draw",
    "model_prob_b",
    "dc_top_scores",
    "scoreline_base_distribution",
    "scoreline_selection_policy",
    "secondary_score_selection_note",
    "secondary_score_audit_candidates",
    "big_win_veto_applied",
    "p_over25",
    "p_under25",
    "p_btts_yes",
    "conformal_90_set",
    "factor_triggers",
    "validation_source",
    "closing_market_prob_a",
    "closing_market_prob_draw",
    "closing_market_prob_b",
    "market_brier",
    "favorite_team",
    "favorite_team_cn",
    "scoreline_constraint_applied",
    "market_spread_cover_prob",
    "model_spread_cover_prob",
    "fused_spread_cover_prob",
    "handicap_prob_win",
    "handicap_prob_draw",
    "handicap_prob_loss",
    "handicap_pick_from_main_score",
    "favorite_win_by_1",
    "favorite_win_by_2_plus",
    "favorite_win_by_3_plus",
    "actual_favorite_margin",
    "hit_favorite_win_by_2_plus",
    "margin_cluster_brier",
    "referee_name",
    "referee_status",
    "referee_source",
    "referee_yellow_cards_per_match",
    "referee_red_cards_per_match",
    "referee_penalties_per_match",
    "referee_fouls_per_match",
    "team_a_discipline_risk",
    "team_b_discipline_risk",
    "referee_strictness_index",
    "referee_penalty_index",
    "referee_red_card_index",
    "referee_tempo_multiplier",
    "referee_goal_multiplier",
    "referee_tail_multiplier",
    "referee_lam_multiplier_a",
    "referee_lam_multiplier_b",
    "referee_adjustment_note",
    "favorite_goal_tail_signal",
    "elite_finisher_tail_signal",
    "underdog_transition_btts_signal",
    "favorite_3plus_tail_multiplier",
    "favorite_4plus_tail_multiplier",
    "btts_favorite_win_tail_multiplier",
    "low_draw_score_multiplier",
    "scoreline_tail_adjustment_note",
]


def main() -> None:
    with open(LEDGER, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            raise SystemExit("prediction_ledger.csv has no header")
        rows = list(reader)
        fieldnames = list(reader.fieldnames)

    for col in AUDIT_COLUMNS:
        if col not in fieldnames:
            fieldnames.append(col)

    with open(LEDGER, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({col: row.get(col, "") for col in fieldnames})

    print(f"updated {LEDGER} with {len(fieldnames)} columns and {len(rows)} rows")


if __name__ == "__main__":
    main()
