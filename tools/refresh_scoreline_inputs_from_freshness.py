#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Refresh scoreline-market input odds from a freshness audit CSV."""

from __future__ import annotations

import argparse
import math
from pathlib import Path
from typing import Any

import pandas as pd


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
        return None


def team_matches(left: Any, right: Any) -> bool:
    a = clean(left).lower()
    b = clean(right).lower()
    return bool(a and b and (a in b or b in a))


def update_row(row: pd.Series, audit_row: pd.Series) -> pd.Series:
    updated = row.copy()

    direct_fields = {
        "moneyline_a": "home_moneyline",
        "moneyline_draw": "draw_moneyline",
        "moneyline_b": "away_moneyline",
        "over_under_line": "over_under",
        "over_odds": "over_odds",
        "under_odds": "under_odds",
        "spread_display": "spread_details",
    }
    for target, source in direct_fields.items():
        value = audit_row.get(source)
        if clean(value):
            updated[target] = value

    spread_team = clean(row.get("spread_team"))
    if team_matches(spread_team, audit_row.get("home_team_espn")):
        line = to_float(audit_row.get("home_spread_line"))
        fav_odds = audit_row.get("home_spread_odds")
        dog_odds = audit_row.get("away_spread_odds")
    elif team_matches(spread_team, audit_row.get("away_team_espn")):
        line = to_float(audit_row.get("away_spread_line"))
        fav_odds = audit_row.get("away_spread_odds")
        dog_odds = audit_row.get("home_spread_odds")
    else:
        line = None
        fav_odds = ""
        dog_odds = ""

    if line is not None:
        updated["spread_line"] = line
    if clean(fav_odds):
        updated["spread_favorite_odds"] = fav_odds
    if clean(dog_odds):
        updated["spread_underdog_odds"] = dog_odds
    return updated


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True)
    parser.add_argument("--freshness", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    inputs = pd.read_csv(args.input)
    freshness = pd.read_csv(args.freshness)
    freshness_by_match = {row["match"]: row for _, row in freshness.iterrows()}
    rows = []
    for _, row in inputs.iterrows():
        audit_row = freshness_by_match.get(row["match"])
        rows.append(update_row(row, audit_row) if audit_row is not None else row)

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(output, index=False, encoding="utf-8")
    print(f"wrote refreshed scoreline inputs -> {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
