#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Audit whether pre-match predictions are fresh enough to keep using.

This is a guardrail for the World Cup workflow: before a match starts, it checks
the latest ledger row, ESPN match status, odds availability, lineup availability,
and whether the official ledger has adopted the latest v4 scoreline-market
calculation when deep handicap spreads are present.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pandas as pd


PROJECT = Path("/Users/zhangxiaobao/Desktop/世界杯")
DEFAULT_LEDGER = PROJECT / "data" / "prediction_ledger.csv"
DEFAULT_OUTPUT = PROJECT / "data" / "prematch_freshness_audit_latest.csv"
DEFAULT_RAW_DIR = PROJECT / "raw"
BJ_TZ = ZoneInfo("Asia/Shanghai")
V4_SYNC_TEXT_COLUMNS = [
    "predicted_score",
    "secondary_scores",
    "handicap_win_draw_loss_pick",
    "over_under_pick",
    "total_goals_view",
    "confidence",
]
V4_SYNC_NUMERIC_COLUMNS = [
    "prob_a_win",
    "prob_draw",
    "prob_b_win",
    "p_over_line",
    "p_under_line",
    "p_btts_yes",
    "confidence_score",
    "market_spread_cover_prob",
    "fused_spread_cover_prob",
    "favorite_win_by_1",
    "favorite_win_by_2_plus",
    "favorite_win_by_3_plus",
]
V4_SYNC_PROB_TOLERANCE = 0.01
MARKET_DRIFT_TOLERANCE = 0.02
MARKET_ODDS_PROB_TOLERANCE = 0.02


def clean(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and math.isnan(value):
        return ""
    text = str(value).strip()
    return "" if text.lower() == "nan" else text


def sync_text(value: Any) -> str:
    return clean(value).replace("；", ";")


def parse_bool(value: Any) -> bool:
    return clean(value).lower() in {"true", "1", "yes", "是"}


def to_float(value: Any) -> float | None:
    text = clean(value)
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def american_prob(odds: float) -> float:
    if odds < 0:
        return -odds / (-odds + 100.0)
    return 100.0 / (odds + 100.0)


def devig(values: list[float]) -> list[float]:
    probs = [american_prob(v) for v in values]
    total = sum(probs)
    return [p / total for p in probs] if total else []


def first_number(value: Any) -> float | None:
    match = re.search(r"[-+]?\d+(?:\.\d+)?", clean(value))
    return float(match.group(0)) if match else None


def load_summary(event_id: str, source_url: str, raw_dir: Path, fetch: bool, audit_date: str) -> tuple[dict[str, Any], Path]:
    raw_path = raw_dir / f"espn_summary_{event_id}_freshness_{audit_date}.json"
    if fetch or not raw_path.exists():
        with urllib.request.urlopen(source_url, timeout=25) as response:
            data = json.load(response)
        raw_dir.mkdir(parents=True, exist_ok=True)
        raw_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        return data, raw_path
    return json.loads(raw_path.read_text(encoding="utf-8")), raw_path


def latest_ledger_row(ledger: pd.DataFrame, match: str) -> pd.Series | None:
    rows = ledger.loc[ledger["match"].eq(match)]
    if rows.empty:
        return None
    return rows.iloc[-1]


def latest_v4_row(v4: pd.DataFrame | None, match: str) -> pd.Series | None:
    if v4 is None or "match" not in v4.columns:
        return None
    rows = v4.loc[v4["match"].eq(match)]
    if rows.empty:
        return None
    return rows.iloc[-1]


def parse_espn_state(summary: dict[str, Any]) -> dict[str, Any]:
    comp = summary.get("header", {}).get("competitions", [{}])[0]
    status = comp.get("status", {}).get("type", {})
    kickoff_utc = datetime.fromisoformat(comp["date"].replace("Z", "+00:00"))
    kickoff_bj = kickoff_utc.astimezone(BJ_TZ)
    competitors = comp.get("competitors", [])
    home = next((c for c in competitors if c.get("homeAway") == "home"), {})
    away = next((c for c in competitors if c.get("homeAway") == "away"), {})
    boxscore_players = summary.get("boxscore", {}).get("players") or []
    rosters = summary.get("rosters") or []
    roster_starter_counts = [
        sum(1 for player in side.get("roster") or [] if player.get("starter"))
        for side in rosters
    ]
    lineups_available = bool(boxscore_players) or (
        len(roster_starter_counts) >= 2 and all(count >= 11 for count in roster_starter_counts[:2])
    )
    odds = (summary.get("pickcenter") or [{}])[0]
    home_odds = odds.get("homeTeamOdds") or {}
    away_odds = odds.get("awayTeamOdds") or {}
    home_ml = to_float(home_odds.get("moneyLine"))
    away_ml = to_float(away_odds.get("moneyLine"))
    draw_ml = to_float(odds.get("drawOdds", {}).get("moneyLine"))
    market_probs = devig([home_ml, draw_ml, away_ml]) if None not in (home_ml, draw_ml, away_ml) else []
    over_odds = to_float(odds.get("overOdds"))
    under_odds = to_float(odds.get("underOdds"))
    total_probs = devig([over_odds, under_odds]) if None not in (over_odds, under_odds) else []
    point_spread = odds.get("pointSpread") or {}
    spread_home = point_spread.get("home", {}).get("close", {})
    spread_away = point_spread.get("away", {}).get("close", {})
    home_spread_line = first_number(spread_home.get("line"))
    away_spread_line = first_number(spread_away.get("line"))
    home_spread_odds = to_float(spread_home.get("odds") or home_odds.get("spreadOdds"))
    away_spread_odds = to_float(spread_away.get("odds") or away_odds.get("spreadOdds"))

    return {
        "kickoff_utc": kickoff_utc,
        "kickoff_bj": kickoff_bj,
        "status_state": clean(status.get("state")),
        "status_description": clean(status.get("description")),
        "status_detail": clean(status.get("detail")),
        "completed": bool(status.get("completed")),
        "home_team": clean(home.get("team", {}).get("displayName")),
        "away_team": clean(away.get("team", {}).get("displayName")),
        "lineups_available": lineups_available,
        "odds_provider": clean(odds.get("provider", {}).get("name")),
        "spread_details": clean(odds.get("details")),
        "over_under": odds.get("overUnder", ""),
        "home_moneyline": home_ml if home_ml is not None else "",
        "draw_moneyline": draw_ml if draw_ml is not None else "",
        "away_moneyline": away_ml if away_ml is not None else "",
        "market_prob_home": round(market_probs[0], 4) if market_probs else "",
        "market_prob_draw": round(market_probs[1], 4) if market_probs else "",
        "market_prob_away": round(market_probs[2], 4) if market_probs else "",
        "over_odds": over_odds if over_odds is not None else "",
        "under_odds": under_odds if under_odds is not None else "",
        "market_prob_over": round(total_probs[0], 4) if total_probs else "",
        "market_prob_under": round(total_probs[1], 4) if total_probs else "",
        "home_spread_line": home_spread_line if home_spread_line is not None else "",
        "away_spread_line": away_spread_line if away_spread_line is not None else "",
        "home_spread_odds": home_spread_odds if home_spread_odds is not None else "",
        "away_spread_odds": away_spread_odds if away_spread_odds is not None else "",
    }


def scoreline_v4_status(official: pd.Series | None, v4_row: pd.Series | None) -> tuple[str, str]:
    if v4_row is None:
        return "无v4计算", "需要运行比分矩阵融合"
    v4_constraint = parse_bool(v4_row.get("scoreline_constraint_applied"))
    if not v4_constraint:
        return "v4已算但未触发深盘", "可保留普通比分矩阵"
    if official is None:
        return "有v4计算但无正式台账", "必须追加正式预测行"
    official_constraint = parse_bool(official.get("scoreline_constraint_applied"))
    if official_constraint:
        return "正式台账已采用v4", "通过"
    return "有v4深盘计算但未写入正式台账", "必须追加v4报告/台账/海报或临场修正版"


def official_v4_sync_status(official: pd.Series | None, v4_row: pd.Series | None) -> tuple[str, float, str]:
    if official is None:
        return "无正式预测", 0.0, ""
    if v4_row is None:
        return "无v4矩阵可比", 0.0, ""

    diffs: list[str] = []
    max_delta = 0.0
    for col in V4_SYNC_TEXT_COLUMNS:
        official_value = sync_text(official.get(col))
        v4_value = sync_text(v4_row.get(col))
        if official_value != v4_value:
            diffs.append(f"{col}:{official_value}->{v4_value}")

    for col in V4_SYNC_NUMERIC_COLUMNS:
        official_value = to_float(official.get(col))
        v4_value = to_float(v4_row.get(col))
        if official_value is None or v4_value is None:
            continue
        delta = abs(official_value - v4_value)
        max_delta = max(max_delta, delta)
        if delta >= V4_SYNC_PROB_TOLERANCE:
            diffs.append(f"{col}:{official_value:.4f}->{v4_value:.4f}")

    if diffs:
        return "正式v4与最新盘口矩阵不一致", round(max_delta, 4), "；".join(diffs)
    return "正式v4与最新矩阵一致", round(max_delta, 4), ""


def team_text_matches(left: Any, right: Any) -> bool:
    left_text = clean(left).lower()
    right_text = clean(right).lower()
    return bool(left_text and right_text and (left_text in right_text or right_text in left_text))


def total_market_probs(row: pd.Series | None) -> list[float]:
    if row is None:
        return []
    over = to_float(row.get("over_odds"))
    under = to_float(row.get("under_odds"))
    if over is None or under is None:
        return []
    return devig([over, under])


def spread_market_prob(row: pd.Series | None, espn: dict[str, Any]) -> tuple[float | None, float | None, float | None]:
    if row is None:
        return None, None, None
    old_fav = to_float(row.get("spread_favorite_odds"))
    old_dog = to_float(row.get("spread_underdog_odds"))
    old_line = to_float(row.get("spread_line"))
    if old_fav is None or old_dog is None:
        return old_line, None, None

    favorite = clean(row.get("spread_team") or row.get("favorite_team"))
    if team_text_matches(favorite, espn.get("home_team")):
        latest_line = to_float(espn.get("home_spread_line"))
        latest_fav_odds = to_float(espn.get("home_spread_odds"))
        latest_dog_odds = to_float(espn.get("away_spread_odds"))
    elif team_text_matches(favorite, espn.get("away_team")):
        latest_line = to_float(espn.get("away_spread_line"))
        latest_fav_odds = to_float(espn.get("away_spread_odds"))
        latest_dog_odds = to_float(espn.get("home_spread_odds"))
    else:
        return old_line, devig([old_fav, old_dog])[0], None

    latest_cover = None
    if latest_fav_odds is not None and latest_dog_odds is not None:
        latest_cover = devig([latest_fav_odds, latest_dog_odds])[0]
    return latest_line, devig([old_fav, old_dog])[0], latest_cover


def market_drift_status(
    official: pd.Series | None,
    espn: dict[str, Any],
    v4_row: pd.Series | None = None,
) -> tuple[str, float, str]:
    if official is None:
        return "无正式预测", 0.0, ""
    source = v4_row if v4_row is not None else official

    checks = [
        ("market_prob_a", espn.get("market_prob_home")),
        ("market_prob_draw", espn.get("market_prob_draw")),
        ("market_prob_b", espn.get("market_prob_away")),
    ]
    diffs: list[str] = []
    max_delta = 0.0
    for col, latest_value in checks:
        old_value = to_float(official.get(col))
        new_value = to_float(latest_value)
        if old_value is None or new_value is None:
            continue
        delta = abs(old_value - new_value)
        max_delta = max(max_delta, delta)
        if delta >= MARKET_DRIFT_TOLERANCE:
            diffs.append(f"{col}:{old_value:.4f}->{new_value:.4f}")

    official_ou = to_float(official.get("over_under_line"))
    source_ou = to_float(source.get("over_under_line"))
    latest_ou = to_float(espn.get("over_under"))
    old_ou = source_ou if source_ou is not None else official_ou
    if old_ou is not None and latest_ou is not None and abs(old_ou - latest_ou) >= 0.01:
        diffs.append(f"over_under_line:{old_ou:g}->{latest_ou:g}")

    old_total_probs = total_market_probs(source)
    latest_over = to_float(espn.get("market_prob_over"))
    latest_under = to_float(espn.get("market_prob_under"))
    if old_total_probs and latest_over is not None and latest_under is not None:
        for col, old_value, latest_value in [
            ("market_prob_over", old_total_probs[0], latest_over),
            ("market_prob_under", old_total_probs[1], latest_under),
        ]:
            delta = abs(old_value - latest_value)
            max_delta = max(max_delta, delta)
            if delta >= MARKET_ODDS_PROB_TOLERANCE:
                diffs.append(f"{col}:{old_value:.4f}->{latest_value:.4f}")

    old_spread_display = clean(source.get("spread_display"))
    latest_spread_display = clean(espn.get("spread_details"))
    if old_spread_display and latest_spread_display and old_spread_display != latest_spread_display:
        diffs.append(f"spread_display:{old_spread_display}->{latest_spread_display}")

    latest_spread_line, old_spread_cover, latest_spread_cover = spread_market_prob(source, espn)
    old_spread_line = to_float(source.get("spread_line"))
    if old_spread_line is not None and latest_spread_line is not None and abs(abs(old_spread_line) - abs(latest_spread_line)) >= 0.01:
        diffs.append(f"spread_line:{old_spread_line:g}->{latest_spread_line:g}")
    if old_spread_cover is not None and latest_spread_cover is not None:
        delta = abs(old_spread_cover - latest_spread_cover)
        max_delta = max(max_delta, delta)
        if delta >= MARKET_ODDS_PROB_TOLERANCE:
            diffs.append(f"market_spread_cover_prob:{old_spread_cover:.4f}->{latest_spread_cover:.4f}")

    if diffs:
        return "盘口漂移需重跑", round(max_delta, 4), "；".join(diffs)
    return "盘口未触发重跑阈值", round(max_delta, 4), ""


def stale_flags(
    minutes_to_kickoff: float,
    official: pd.Series | None,
    espn: dict[str, Any],
    v4_action: str,
    official_v4_sync: str,
    market_drift: str,
    odds_refreshed: bool,
) -> list[str]:
    flags: list[str] = []
    if official is None:
        flags.append("无预测台账")
        return flags

    match_started = minutes_to_kickoff <= 0 or espn.get("status_state") not in {"", "pre"}
    if match_started:
        if official_v4_sync == "正式v4与最新盘口矩阵不一致" or "必须" in v4_action:
            flags.append("已开赛：禁止赛中重跑，仅可补录赛前锁定版本")
        if not clean(official.get("poster_path")):
            flags.append("缺海报路径")
        if not clean(official.get("report_path")):
            flags.append("缺报告路径")
        return flags

    if minutes_to_kickoff <= 180 and not espn["lineups_available"]:
        flags.append("开赛3小时内首发未核")
    if minutes_to_kickoff <= 90 and not espn["lineups_available"]:
        flags.append("开赛90分钟内必须继续刷官方首发")
    if espn["odds_provider"] and minutes_to_kickoff <= 360 and not odds_refreshed:
        flags.append("开赛6小时内盘口需复核")
    if "必须" in v4_action:
        flags.append("v4比分矩阵未正式落账")
    if official_v4_sync == "正式v4与最新盘口矩阵不一致":
        flags.append("正式v4需同步最新盘口矩阵")
    if market_drift == "盘口漂移需重跑":
        flags.append("盘口漂移超过阈值需重跑")
    if not clean(official.get("poster_path")):
        flags.append("缺海报路径")
    if not clean(official.get("report_path")):
        flags.append("缺报告路径")
    return flags


def next_check(
    espn: dict[str, Any],
    minutes_to_kickoff: float,
    flags: list[str],
    now: datetime,
) -> tuple[str, str]:
    if espn["completed"]:
        return "", "比赛已结束，进入赛后复盘"
    if minutes_to_kickoff <= 0 or espn.get("status_state") not in {"", "pre"}:
        if flags:
            return now.strftime("%Y-%m-%d %H:%M"), "立即处理：" + "；".join(flags)
        return "", "比赛进行中，锁定赛前版本，等待赛后复盘"
    if flags:
        lineup_wait_flags = {"开赛3小时内首发未核", "开赛90分钟内必须继续刷官方首发"}
        if set(flags).issubset(lineup_wait_flags):
            if "开赛90分钟内必须继续刷官方首发" in flags:
                return (now + pd.Timedelta(minutes=5)).strftime("%Y-%m-%d %H:%M"), "官方首发未出，赛前90分钟内每5分钟刷新"
            return (now + pd.Timedelta(minutes=15)).strftime("%Y-%m-%d %H:%M"), "官方首发未出，赛前3小时内每15分钟刷新"
        return now.strftime("%Y-%m-%d %H:%M"), "立即处理：" + "；".join(flags)
    kickoff = espn["kickoff_bj"]
    if not espn["lineups_available"]:
        if minutes_to_kickoff > 180:
            return (kickoff - pd.Timedelta(minutes=180)).strftime("%Y-%m-%d %H:%M"), "赛前3小时首发/伤停复核"
        if minutes_to_kickoff > 90:
            return (kickoff - pd.Timedelta(minutes=90)).strftime("%Y-%m-%d %H:%M"), "赛前90分钟官方首发复核"
        return now.strftime("%Y-%m-%d %H:%M"), "等待官方首发，需高频刷新"
    if minutes_to_kickoff > 30:
        return (kickoff - pd.Timedelta(minutes=30)).strftime("%Y-%m-%d %H:%M"), "赛前30分钟最终盘口/首发确认"
    return now.strftime("%Y-%m-%d %H:%M"), "临场最终复核"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date", required=True, help="Prediction date in YYYY-MM-DD")
    parser.add_argument("--event-map", required=True, help="CSV with date, match, event_id, source_url")
    parser.add_argument("--ledger", default=str(DEFAULT_LEDGER))
    parser.add_argument("--v4", default="", help="Optional v4 scoreline-market output CSV")
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    parser.add_argument("--raw-dir", default=str(DEFAULT_RAW_DIR))
    parser.add_argument("--fetch", action="store_true", help="Fetch fresh ESPN summaries before auditing")
    parser.add_argument("--now", default="", help="Override current time, ISO format")
    args = parser.parse_args()

    now = datetime.fromisoformat(args.now).astimezone(BJ_TZ) if args.now else datetime.now(BJ_TZ)
    event_map = pd.read_csv(args.event_map, dtype=str).fillna("")
    event_map = event_map.loc[event_map["date"].eq(args.date)]
    ledger = pd.read_csv(args.ledger, dtype=str).fillna("")
    v4 = pd.read_csv(args.v4, dtype=str).fillna("") if args.v4 else None

    rows = []
    for item in event_map.to_dict("records"):
        match = item["match"]
        summary, raw_path = load_summary(
            event_id=item["event_id"],
            source_url=item["source_url"],
            raw_dir=Path(args.raw_dir),
            fetch=args.fetch,
            audit_date=args.date,
        )
        espn = parse_espn_state(summary)
        official = latest_ledger_row(ledger, match)
        v4_row = latest_v4_row(v4, match)
        v4_status, v4_action = scoreline_v4_status(official, v4_row)
        sync_status, sync_max_delta, sync_diff_fields = official_v4_sync_status(official, v4_row)
        market_drift, market_max_delta, market_diff_fields = market_drift_status(official, espn, v4_row)
        minutes_to_kickoff = (espn["kickoff_bj"] - now).total_seconds() / 60.0
        match_started = minutes_to_kickoff <= 0 or espn.get("status_state") not in {"", "pre"}
        if match_started and market_drift == "盘口漂移需重跑":
            market_drift = "已开赛，忽略赛中盘口漂移"
        flags = stale_flags(
            minutes_to_kickoff,
            official,
            espn,
            v4_action,
            sync_status,
            market_drift,
            odds_refreshed=args.fetch,
        )
        next_check_bj, next_check_reason = next_check(espn, minutes_to_kickoff, flags, now)

        rows.append(
            {
                "audit_time_bj": now.strftime("%Y-%m-%d %H:%M:%S%z"),
                "date": args.date,
                "match": match,
                "event_id": item["event_id"],
                "status": espn["status_description"],
                "status_detail": espn["status_detail"],
                "kickoff_bj": espn["kickoff_bj"].strftime("%Y-%m-%d %H:%M"),
                "minutes_to_kickoff": round(minutes_to_kickoff, 1),
                "home_team_espn": espn["home_team"],
                "away_team_espn": espn["away_team"],
                "lineups_available": espn["lineups_available"],
                "odds_provider": espn["odds_provider"],
                "spread_details": espn["spread_details"],
                "over_under": espn["over_under"],
                "over_odds": espn["over_odds"],
                "under_odds": espn["under_odds"],
                "market_prob_over": espn["market_prob_over"],
                "market_prob_under": espn["market_prob_under"],
                "home_moneyline": espn["home_moneyline"],
                "draw_moneyline": espn["draw_moneyline"],
                "away_moneyline": espn["away_moneyline"],
                "market_prob_home": espn["market_prob_home"],
                "market_prob_draw": espn["market_prob_draw"],
                "market_prob_away": espn["market_prob_away"],
                "home_spread_line": espn["home_spread_line"],
                "away_spread_line": espn["away_spread_line"],
                "home_spread_odds": espn["home_spread_odds"],
                "away_spread_odds": espn["away_spread_odds"],
                "latest_report_version": clean(official.get("report_version")) if official is not None else "",
                "latest_predicted_score": clean(official.get("predicted_score")) if official is not None else "",
                "latest_secondary_scores": clean(official.get("secondary_scores")) if official is not None else "",
                "official_scoreline_constraint": clean(official.get("scoreline_constraint_applied")) if official is not None else "",
                "v4_predicted_score": clean(v4_row.get("predicted_score")) if v4_row is not None else "",
                "v4_secondary_scores": clean(v4_row.get("secondary_scores")) if v4_row is not None else "",
                "v4_favorite_win_by_2_plus": clean(v4_row.get("favorite_win_by_2_plus")) if v4_row is not None else "",
                "v4_status": v4_status,
                "official_v4_sync": sync_status,
                "official_v4_max_prob_delta": sync_max_delta,
                "official_v4_diff_fields": sync_diff_fields,
                "market_drift": market_drift,
                "market_max_prob_delta": market_max_delta,
                "market_diff_fields": market_diff_fields,
                "required_action": "；".join(flags) if flags else "通过",
                "next_check_bj": next_check_bj,
                "next_check_reason": next_check_reason,
                "audit_note": v4_action,
                "source_url": item["source_url"],
                "raw_path": str(raw_path),
            }
        )

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(output, index=False, encoding="utf-8")
    print(f"wrote {len(rows)} freshness rows -> {output}")


if __name__ == "__main__":
    main()
