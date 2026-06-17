#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Audit official lineups and whether they force a model rerun."""

from __future__ import annotations

import argparse
import json
import math
import re
import unicodedata
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pandas as pd


PROJECT = Path("/Users/zhangxiaobao/Desktop/世界杯")
BJ_TZ = ZoneInfo("Asia/Shanghai")


def clean(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and math.isnan(value):
        return ""
    text = str(value).strip()
    return "" if text.lower() == "nan" else text


def normalize_name(value: str) -> str:
    text = clean(value)
    text = re.sub(r"\([^)]*\)", "", text)
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = text.lower()
    text = re.sub(r"[^a-z0-9\s-]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def name_tokens(value: str) -> set[str]:
    text = normalize_name(value)
    tokens = {part for part in re.split(r"[\s-]+", text) if len(part) >= 3}
    return tokens


def name_matches(expected: str, actual: str) -> bool:
    exp = normalize_name(expected)
    act = normalize_name(actual)
    if not exp or not act:
        return False
    if exp in act or act in exp:
        return True
    exp_tokens = name_tokens(exp)
    act_tokens = name_tokens(act)
    if not exp_tokens or not act_tokens:
        return False
    return bool(exp_tokens & act_tokens)


def fetch_summary(event_id: str, source_url: str, raw_dir: Path, fetch: bool, suffix: str) -> tuple[dict[str, Any], Path]:
    raw_path = raw_dir / f"espn_summary_{event_id}_{suffix}.json"
    if fetch or not raw_path.exists():
        with urllib.request.urlopen(source_url, timeout=25) as response:
            data = json.load(response)
        raw_dir.mkdir(parents=True, exist_ok=True)
        raw_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        return data, raw_path
    return json.loads(raw_path.read_text(encoding="utf-8")), raw_path


def kickoff_bj(summary: dict[str, Any]) -> datetime:
    comp = summary.get("header", {}).get("competitions", [{}])[0]
    return datetime.fromisoformat(comp["date"].replace("Z", "+00:00")).astimezone(BJ_TZ)


def latest_ledger_row(ledger: pd.DataFrame, match: str, report_version: str = "") -> pd.Series | None:
    rows = ledger.loc[ledger["match"].astype(str).eq(match)]
    if report_version:
        scoped = rows.loc[rows["report_version"].astype(str).eq(report_version)]
        if not scoped.empty:
            return scoped.iloc[-1]
    if rows.empty:
        return None
    return rows.iloc[-1]


def parse_report_expected_lineups(report_path: Path) -> list[list[str]]:
    if not report_path.exists():
        return []
    text = report_path.read_text(encoding="utf-8")
    lineups: list[list[str]] = []
    for match in re.finditer(r"预计首发[:：]\s*([^\n]+)", text):
        raw = match.group(1)
        raw = re.sub(r"^(预计|预测)\s*[:：]\s*", "", raw)
        players = [part.strip() for part in re.split(r"[;；、,，]", raw) if part.strip()]
        if players:
            lineups.append(players)
    return lineups[:2]


def parse_rosters(summary: dict[str, Any]) -> list[dict[str, Any]]:
    parsed: list[dict[str, Any]] = []
    for side in summary.get("rosters") or []:
        team_name = clean(side.get("team", {}).get("displayName"))
        roster = side.get("roster") or []
        starters = []
        substitutes = []
        for item in roster:
            athlete = item.get("athlete") or {}
            player = {
                "name": clean(athlete.get("displayName") or athlete.get("fullName")),
                "short_name": clean(athlete.get("shortName")),
                "jersey": clean(item.get("jersey")),
                "position": clean((item.get("position") or {}).get("abbreviation")),
                "position_name": clean((item.get("position") or {}).get("displayName")),
            }
            if item.get("starter"):
                starters.append(player)
            else:
                substitutes.append(player)
        parsed.append(
            {
                "team": team_name,
                "home_away": clean(side.get("homeAway")),
                "formation": clean(side.get("formation")),
                "starters": starters,
                "substitutes": substitutes,
            }
        )
    return parsed


def compare_expected(expected: list[str], actual_players: list[dict[str, str]]) -> tuple[int, int, str, str]:
    actual_names = [player["name"] for player in actual_players]
    matched: list[str] = []
    missing: list[str] = []
    for expected_name in expected:
        if any(name_matches(expected_name, actual) for actual in actual_names):
            matched.append(expected_name)
        else:
            missing.append(expected_name)
    unexpected = [
        actual
        for actual in actual_names
        if not any(name_matches(expected_name, actual) for expected_name in expected)
    ]
    return len(matched), len(expected), "; ".join(missing), "; ".join(unexpected)


def goalkeeper_name(players: list[dict[str, str]]) -> str:
    for player in players:
        if player.get("position") == "G" or "goalkeeper" in player.get("position_name", "").lower():
            return player["name"]
    return players[0]["name"] if players else ""


def build_action(
    minutes_to_kickoff: float,
    home_starters: int,
    away_starters: int,
    home_match_rate: float | None,
    away_match_rate: float | None,
    home_gk_changed: bool,
    away_gk_changed: bool,
) -> str:
    if home_starters < 11 or away_starters < 11:
        if minutes_to_kickoff <= 180:
            return "官方首发未出或不完整，继续刷新"
        return "未到3小时窗口，等待官方首发"
    flags: list[str] = []
    if home_match_rate is not None and home_match_rate < 0.82:
        flags.append("主队首发与预计差异大")
    if away_match_rate is not None and away_match_rate < 0.82:
        flags.append("客队首发与预计差异大")
    if home_gk_changed:
        flags.append("主队门将与预计不一致")
    if away_gk_changed:
        flags.append("客队门将与预计不一致")
    if flags:
        flags.append("必须重跑模型")
        return "；".join(flags)
    return "首发兑现，可进入最终盘口复核"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date", required=True)
    parser.add_argument("--event-map", required=True)
    parser.add_argument("--ledger", default="data/prediction_ledger.csv")
    parser.add_argument("--report-version", default="")
    parser.add_argument("--output", required=True)
    parser.add_argument("--raw-dir", default="raw")
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--now", default="")
    args = parser.parse_args()

    now = datetime.fromisoformat(args.now).astimezone(BJ_TZ) if args.now else datetime.now(BJ_TZ)
    event_map = pd.read_csv(args.event_map, dtype=str).fillna("")
    event_map = event_map.loc[event_map["date"].eq(args.date)]
    ledger = pd.read_csv(args.ledger, dtype=str).fillna("")
    rows: list[dict[str, Any]] = []

    for item in event_map.to_dict("records"):
        match = item["match"]
        summary, raw_path = fetch_summary(
            item["event_id"],
            item["source_url"],
            Path(args.raw_dir),
            args.fetch,
            f"lineup_audit_{args.date}",
        )
        kickoff = kickoff_bj(summary)
        minutes_to_kickoff = (kickoff - now).total_seconds() / 60.0
        ledger_row = latest_ledger_row(ledger, match, args.report_version)
        report_path = Path(clean(ledger_row.get("report_path"))) if ledger_row is not None else Path()
        expected = parse_report_expected_lineups(report_path) if report_path else []
        rosters = parse_rosters(summary)

        home = next((team for team in rosters if team["home_away"] == "home"), rosters[0] if rosters else {})
        away = next((team for team in rosters if team["home_away"] == "away"), rosters[1] if len(rosters) > 1 else {})
        home_starters = home.get("starters", [])
        away_starters = away.get("starters", [])
        home_expected = expected[0] if len(expected) >= 1 else []
        away_expected = expected[1] if len(expected) >= 2 else []

        home_matched = home_expected_total = away_matched = away_expected_total = 0
        home_missing = home_unexpected = away_missing = away_unexpected = ""
        if home_expected and home_starters:
            home_matched, home_expected_total, home_missing, home_unexpected = compare_expected(home_expected, home_starters)
        if away_expected and away_starters:
            away_matched, away_expected_total, away_missing, away_unexpected = compare_expected(away_expected, away_starters)

        home_match_rate = (home_matched / home_expected_total) if home_expected_total else None
        away_match_rate = (away_matched / away_expected_total) if away_expected_total else None
        expected_home_gk = home_expected[0] if home_expected else ""
        expected_away_gk = away_expected[0] if away_expected else ""
        actual_home_gk = goalkeeper_name(home_starters)
        actual_away_gk = goalkeeper_name(away_starters)
        home_gk_changed = bool(expected_home_gk and actual_home_gk and not name_matches(expected_home_gk, actual_home_gk))
        away_gk_changed = bool(expected_away_gk and actual_away_gk and not name_matches(expected_away_gk, actual_away_gk))
        action = build_action(
            minutes_to_kickoff,
            len(home_starters),
            len(away_starters),
            home_match_rate,
            away_match_rate,
            home_gk_changed,
            away_gk_changed,
        )

        rows.append(
            {
                "audit_time_bj": now.strftime("%Y-%m-%d %H:%M:%S%z"),
                "date": args.date,
                "match": match,
                "event_id": item["event_id"],
                "kickoff_bj": kickoff.strftime("%Y-%m-%d %H:%M"),
                "minutes_to_kickoff": round(minutes_to_kickoff, 1),
                "home_team": home.get("team", ""),
                "away_team": away.get("team", ""),
                "official_lineups_available": len(home_starters) >= 11 and len(away_starters) >= 11,
                "home_formation": home.get("formation", ""),
                "away_formation": away.get("formation", ""),
                "home_starter_count": len(home_starters),
                "away_starter_count": len(away_starters),
                "home_starters": "; ".join(player["name"] for player in home_starters),
                "away_starters": "; ".join(player["name"] for player in away_starters),
                "home_expected_count": len(home_expected),
                "away_expected_count": len(away_expected),
                "home_expected_match_rate": round(home_match_rate, 3) if home_match_rate is not None else "",
                "away_expected_match_rate": round(away_match_rate, 3) if away_match_rate is not None else "",
                "home_missing_expected": home_missing,
                "away_missing_expected": away_missing,
                "home_unexpected_starters": home_unexpected,
                "away_unexpected_starters": away_unexpected,
                "expected_home_gk": expected_home_gk,
                "actual_home_gk": actual_home_gk,
                "expected_away_gk": expected_away_gk,
                "actual_away_gk": actual_away_gk,
                "required_action": action,
                "report_path": str(report_path) if report_path else "",
                "source_url": item["source_url"],
                "raw_path": str(raw_path),
            }
        )

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(output, index=False, encoding="utf-8")
    print(f"wrote {len(rows)} lineup audit rows -> {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
