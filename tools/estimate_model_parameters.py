#!/usr/bin/env python3
"""Estimate all v2 model parameters from 2018/2022 StatsBomb data.

Key improvement over v1: uses xG data (more stable) + actual goals,
with shrinkage regularization for teams with few matches.
Output written to data/model/ — consumed by GPT-5.5 via CSV lookups + simple formulas.
"""

from __future__ import annotations

import csv
import math
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set, Tuple

PROJECT = Path("/Users/zhangxiaobao/Desktop/世界杯")
DATA = PROJECT / "data"
OUT = DATA / "model"
OUT.mkdir(parents=True, exist_ok=True)

BASELINE = 1.35          # avg goals per team per match in World Cup
HOME_ADV_LOG = 0.22      # home advantage in log space (~+25% goals)
SHRINK_K = 4.0           # regularization: matches needed for full weight
XG_WEIGHT = 0.65         # blend: weight on xG vs actual goals
MARKET_BRIER_EST = 0.105 # estimated market Brier for World Cup
MIN_DC_TAU = 0.05        # prevents invalid negative low-score mass
RHO_GRID = [round(x * 0.05 - 0.25, 2) for x in range(11)]

CALIBRATION_COLUMNS = [
    "date", "match", "team_a", "team_b",
    "prob_a", "prob_draw", "prob_b",
    "market_prob_a", "market_prob_draw", "market_prob_b",
    "lambda_a", "lambda_b", "rho",
    "actual_a", "actual_b",
    "brier_model", "brier_market", "direction_hit",
    "w_model_new", "notes",
]

# ── Helpers ──────────────────────────────────────────────────────────

def poisson_pmf(k: int, lam: float) -> float:
    if lam <= 0:
        return 1.0 if k == 0 else 0.0
    return math.exp(k * math.log(lam) - lam - math.lgamma(k + 1))

def dixon_coles_tau(x: int, y: int, lam_h: float, lam_a: float,
                    rho: float) -> float:
    if x == 0 and y == 0:
        tau = 1.0 - lam_h * lam_a * rho
    elif x == 0 and y == 1:
        tau = 1.0 + lam_h * rho
    elif x == 1 and y == 0:
        tau = 1.0 + lam_a * rho
    elif x == 1 and y == 1:
        tau = 1.0 - rho
    else:
        tau = 1.0
    return max(MIN_DC_TAU, tau)

def expected_goals(
    attack_alpha: float,
    opponent_defense_delta: float,
    location_log: float = 0.0,
    factor_log: float = 0.0,
) -> float:
    """
    Convert attack/defense parameters into expected goals.

    delta is defined as log(blended goals/xGA against per match / BASELINE).
    Negative delta means a better defense, so the opponent's delta is added:
    strong defense lowers lambda; weak defense raises lambda.
    """
    return BASELINE * math.exp(
        attack_alpha + opponent_defense_delta + location_log + factor_log
    )

def win_draw_loss_probs(lam_h: float, lam_a: float, rho: float,
                        max_g: int = 8) -> Tuple[float, float, float]:
    joint = {}
    total = 0.0
    for x in range(max_g + 1):
        for y in range(max_g + 1):
            p = (poisson_pmf(x, lam_h) * poisson_pmf(y, lam_a) *
                 dixon_coles_tau(x, y, lam_h, lam_a, rho))
            joint[(x, y)] = p
            total += p
    p_h = p_d = p_a = 0.0
    for (x, y), p in joint.items():
        p_n = p / total
        if x > y:      p_h += p_n
        elif x == y:   p_d += p_n
        else:          p_a += p_n
    return p_h, p_d, p_a

def brier_3way(ph: float, pd: float, pa: float,
               gh: int, ga: int) -> float:
    if gh > ga:     t = (1, 0, 0)
    elif gh == ga:  t = (0, 1, 0)
    else:           t = (0, 0, 1)
    return ((ph - t[0])**2 + (pd - t[1])**2 + (pa - t[2])**2) / 3

# ── Data Loading ─────────────────────────────────────────────────────

@dataclass
class MatchRecord:
    season: int; match_id: int; stage: str
    home_team: str; away_team: str
    home_score: int; away_score: int

def load_matches() -> List[MatchRecord]:
    ms = []
    path = DATA / "worldcup_2018_2022_match_index_statsbomb.csv"
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            ms.append(MatchRecord(
                season=int(row["season"]),
                match_id=int(row["match_id"]),
                stage=row["stage"],
                home_team=row["home_team"].strip(),
                away_team=row["away_team"].strip(),
                home_score=int(row["home_score"]),
                away_score=int(row["away_score"]),
            ))
    return ms

@dataclass
class TeamTournament:
    team: str; season: int; matches: int
    goals_for: float; goals_against: float
    xg_for: float; xg_against: float
    set_piece_xg: float

def load_team_tournaments() -> List[TeamTournament]:
    tt = []
    path = DATA / "worldcup_2018_2022_team_tournament_summary_statsbomb.csv"
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            tt.append(TeamTournament(
                team=row["team"].strip(),
                season=int(row["season"]),
                matches=int(row["matches"]) if row["matches"] else 3,
                goals_for=float(row["goals_for"]) if row["goals_for"] else 0,
                goals_against=float(row["goals_against"]) if row["goals_against"] else 0,
                xg_for=float(row["xg_for"]) if row["xg_for"] else 0,
                xg_against=float(row["xg_against"]) if row["xg_against"] else 0,
                set_piece_xg=float(row["set_piece_xg_for"]) if row["set_piece_xg_for"] else 0,
            ))
    return tt

def load_2026_teams() -> List[str]:
    ts = []
    path = DATA / "world_cup_2026_team_public_roster_index_guardian.csv"
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            ts.append(row["team"].strip())
    return ts

# ── Confederation ────────────────────────────────────────────────────

CONFED_MAP = {
    "Russia": "UEFA", "Saudi Arabia": "AFC", "Egypt": "CAF",
    "Uruguay": "CONMEBOL", "Morocco": "CAF", "Iran": "AFC",
    "Portugal": "UEFA", "Spain": "UEFA", "France": "UEFA",
    "Australia": "AFC", "Argentina": "CONMEBOL", "Iceland": "UEFA",
    "Peru": "CONMEBOL", "Denmark": "UEFA", "Croatia": "UEFA",
    "Nigeria": "CAF", "Costa Rica": "CONCACAF", "Serbia": "UEFA",
    "Germany": "UEFA", "Mexico": "CONCACAF", "Brazil": "CONMEBOL",
    "Switzerland": "UEFA", "Sweden": "UEFA", "South Korea": "AFC",
    "Belgium": "UEFA", "Panama": "CONCACAF", "Tunisia": "CAF",
    "England": "UEFA", "Colombia": "CONMEBOL", "Japan": "AFC",
    "Poland": "UEFA", "Senegal": "CAF", "Qatar": "AFC",
    "Ecuador": "CONMEBOL", "Netherlands": "UEFA",
    "United States": "CONCACAF", "Wales": "UEFA", "Cameroon": "CAF",
    "Canada": "CONCACAF", "Ghana": "CAF",
    "Czechia": "UEFA", "South Africa": "CAF",
    "Bosnia and Herzegovina": "UEFA", "Haiti": "CONCACAF",
    "Scotland": "UEFA", "Turkey": "UEFA", "Paraguay": "CONMEBOL",
    "Curaçao": "CONCACAF", "Côte d'Ivoire": "CAF",
    "Norway": "UEFA", "Iraq": "AFC", "Algeria": "CAF",
    "Austria": "UEFA", "Jordan": "AFC", "DR Congo": "CAF",
    "Uzbekistan": "AFC", "New Zealand": "OFC", "Cape Verde": "CAF",
}

PARAMETER_COPY_ALIASES = {
    "USA": "United States",
}

TEAM_ALIAS_GROUPS = {
    "Algeria": ["阿尔及利亚"],
    "Argentina": ["阿根廷"],
    "Australia": ["澳大利亚"],
    "Austria": ["奥地利"],
    "Belgium": ["比利时"],
    "Bosnia and Herzegovina": ["Bosnia", "Bosnia-Herzegovina", "波黑", "波斯尼亚和黑塞哥维那"],
    "Brazil": ["巴西"],
    "Canada": ["加拿大"],
    "Cape Verde": ["Cabo Verde", "佛得角"],
    "Colombia": ["哥伦比亚"],
    "Croatia": ["克罗地亚"],
    "Curaçao": ["Curacao", "库拉索"],
    "Czechia": ["Czech Republic", "捷克", "捷克共和国"],
    "Côte d'Ivoire": ["Ivory Coast", "Cote d'Ivoire", "科特迪瓦", "象牙海岸"],
    "DR Congo": ["Congo DR", "Democratic Republic of Congo", "刚果民主共和国", "民主刚果"],
    "Ecuador": ["厄瓜多尔"],
    "Egypt": ["埃及"],
    "England": ["英格兰"],
    "France": ["法国"],
    "Germany": ["德国"],
    "Ghana": ["加纳"],
    "Haiti": ["海地"],
    "Iran": ["IR Iran", "伊朗"],
    "Iraq": ["伊拉克"],
    "Japan": ["日本"],
    "Jordan": ["约旦"],
    "Mexico": ["墨西哥"],
    "Morocco": ["摩洛哥"],
    "Netherlands": ["Holland", "荷兰"],
    "New Zealand": ["新西兰"],
    "Norway": ["挪威"],
    "Panama": ["巴拿马"],
    "Paraguay": ["巴拉圭"],
    "Portugal": ["葡萄牙"],
    "Qatar": ["卡塔尔"],
    "Saudi Arabia": ["Saudi", "沙特", "沙特阿拉伯"],
    "Scotland": ["苏格兰"],
    "Senegal": ["塞内加尔"],
    "South Africa": ["南非"],
    "South Korea": ["Korea Republic", "Republic of Korea", "韩国"],
    "Spain": ["西班牙"],
    "Sweden": ["瑞典"],
    "Switzerland": ["瑞士"],
    "Tunisia": ["突尼斯"],
    "Turkey": ["Türkiye", "Turkiye", "土耳其"],
    "USA": ["United States", "United States of America", "USMNT", "美国"],
    "Uruguay": ["乌拉圭"],
    "Uzbekistan": ["乌兹别克斯坦"],
}

def confederation(team: str) -> str:
    return CONFED_MAP.get(team, "UEFA")

# ── Step 1: Alpha/Delta from xG-blended tournament data ──────────────

def estimate_alpha_delta(
    tournaments: List[TeamTournament],
    seasons: Optional[Set[int]] = None,
) -> Dict[str, Tuple[float, float]]:
    """
    Estimate attack (alpha) and defense (delta) for each team.

    Uses xG-blended tournament data with shrinkage:
      raw_attack  = log(blend_per_match / BASELINE)
      raw_defense = log(blend_against_per_match / BASELINE)

      blend = XG_WEIGHT * xG + (1-XG_WEIGHT) * actual_goals

      alpha = raw_attack * n_matches / (n_matches + SHRINK_K)
      delta = raw_defense * n_matches / (n_matches + SHRINK_K)

    Teams with both 2018 and 2022 appearances get pooled estimates.
    """
    # Aggregate across tournaments per team
    team_data = defaultdict(lambda: {
        "matches": 0, "goals_for": 0.0, "goals_against": 0.0,
        "xg_for": 0.0, "xg_against": 0.0, "set_piece_xg": 0.0,
    })
    for t in tournaments:
        if seasons is not None and t.season not in seasons:
            continue
        d = team_data[t.team]
        d["matches"] += t.matches
        d["goals_for"] += t.goals_for
        d["goals_against"] += t.goals_against
        d["xg_for"] += t.xg_for
        d["xg_against"] += t.xg_against
        d["set_piece_xg"] += t.set_piece_xg

    result = {}
    for team, d in team_data.items():
        n = d["matches"]
        if n == 0:
            continue
        # Blend xG and actual goals per match
        blend_for = (XG_WEIGHT * d["xg_for"] + (1 - XG_WEIGHT)
                     * d["goals_for"]) / n
        blend_against = (XG_WEIGHT * d["xg_against"] + (1 - XG_WEIGHT)
                         * d["goals_against"]) / n

        # Raw log-ratios
        raw_attack = math.log(max(blend_for, 0.3) / BASELINE)
        raw_defense = math.log(max(blend_against, 0.3) / BASELINE)

        # Shrinkage toward 0 (league average)
        shrinkage = n / (n + SHRINK_K)
        alpha = raw_attack * shrinkage
        delta = raw_defense * shrinkage

        result[team] = (round(alpha, 4), round(delta, 4))

    return result


def fill_2026_teams(
    alpha_delta: Dict[str, Tuple[float, float]],
    teams_2026: List[str],
) -> Dict[str, Tuple[float, float]]:
    """Fill in alpha/delta for 2026 teams not in 2018/2022."""
    # Per-confederation averages
    confed_alpha = defaultdict(list)
    confed_delta = defaultdict(list)
    for team, (a, d) in alpha_delta.items():
        c = confederation(team)
        confed_alpha[c].append(a)
        confed_delta[c].append(d)

    defaults = {}
    for c in set(list(confed_alpha.keys()) + ["OFC"]):
        alist = confed_alpha.get(c, [0.0])
        dlist = confed_delta.get(c, [0.0])
        defaults[c] = (
            sum(alist) / len(alist) if alist else 0.0,
            sum(dlist) / len(dlist) if dlist else 0.0,
        )

    full = dict(alpha_delta)
    for team in teams_2026:
        if team not in full:
            source_team = PARAMETER_COPY_ALIASES.get(team)
            if source_team in full:
                full[team] = full[source_team]
            else:
                c = confederation(team)
                a_def, d_def = defaults.get(c, (0.0, 0.0))
                full[team] = (round(a_def, 4), round(d_def, 4))

    return full

def teams_from_matches(matches: Iterable[MatchRecord]) -> List[str]:
    teams = set()
    for m in matches:
        teams.add(m.home_team)
        teams.add(m.away_team)
    return sorted(teams)

def fill_required_teams(
    alpha_delta: Dict[str, Tuple[float, float]],
    required_teams: Iterable[str],
) -> Dict[str, Tuple[float, float]]:
    """Fill teams missing from a training split with confederation priors."""
    full = dict(alpha_delta)
    confed_alpha = defaultdict(list)
    confed_delta = defaultdict(list)
    for team, (a, d) in alpha_delta.items():
        c = confederation(team)
        confed_alpha[c].append(a)
        confed_delta[c].append(d)

    global_alpha = [a for a, _ in alpha_delta.values()] or [0.0]
    global_delta = [d for _, d in alpha_delta.values()] or [0.0]
    global_default = (
        sum(global_alpha) / len(global_alpha),
        sum(global_delta) / len(global_delta),
    )

    for team in required_teams:
        if team in full:
            continue
        c = confederation(team)
        alist = confed_alpha.get(c)
        dlist = confed_delta.get(c)
        if alist and dlist:
            full[team] = (round(sum(alist) / len(alist), 4),
                          round(sum(dlist) / len(dlist), 4))
        else:
            full[team] = (round(global_default[0], 4),
                          round(global_default[1], 4))
    return full

# ── Step 2: Dixon-Coles rho calibration ─────────────────────────────

def calibrate_rho(
    matches: List[MatchRecord],
    alpha_delta: Dict[str, Tuple[float, float]],
) -> Tuple[float, List[float]]:
    """Grid search rho minimizing Brier Score. Returns (best_rho, briers)."""
    best_rho = -0.08
    best_brier = float("inf")
    brier_list = []

    for rho_cand in RHO_GRID:
        total_b = 0.0
        for m in matches:
            ah, dh = alpha_delta.get(m.home_team, (0.0, 0.0))
            aa, da = alpha_delta.get(m.away_team, (0.0, 0.0))
            lam_h = expected_goals(ah, da, HOME_ADV_LOG)
            lam_a = expected_goals(aa, dh)
            ph, pd, pa = win_draw_loss_probs(lam_h, lam_a, rho_cand)
            total_b += brier_3way(ph, pd, pa, m.home_score, m.away_score)
        avg_b = total_b / len(matches)
        brier_list.append(avg_b)
        if avg_b < best_brier:
            best_brier = avg_b
            best_rho = rho_cand

    return best_rho, brier_list

# ── Step 3: Full Backtest ────────────────────────────────────────────

@dataclass
class BacktestResult:
    match: MatchRecord
    prob_h: float; prob_d: float; prob_a: float
    lam_h: float; lam_a: float
    brier: float
    direction_hit: bool

@dataclass
class ValidationResult:
    validation_type: str
    train_seasons: str
    test_season: int
    rho: float
    result: BacktestResult

def run_backtest(
    matches: List[MatchRecord],
    alpha_delta: Dict[str, Tuple[float, float]],
    rho: float,
) -> List[BacktestResult]:
    results = []
    for m in matches:
        ah, dh = alpha_delta.get(m.home_team, (0.0, 0.0))
        aa, da = alpha_delta.get(m.away_team, (0.0, 0.0))
        lam_h = expected_goals(ah, da, HOME_ADV_LOG)
        lam_a = expected_goals(aa, dh)
        ph, pd, pa = win_draw_loss_probs(lam_h, lam_a, rho)
        b = brier_3way(ph, pd, pa, m.home_score, m.away_score)
        dh = ((m.home_score > m.away_score and ph > max(pd, pa))
              or (m.home_score == m.away_score and pd > max(ph, pa))
              or (m.home_score < m.away_score and pa > max(ph, pd)))
        results.append(BacktestResult(
            match=m, prob_h=ph, prob_d=pd, prob_a=pa,
            lam_h=lam_h, lam_a=lam_a, brier=b, direction_hit=dh,
        ))
    return results

def run_blocked_validation(
    matches: List[MatchRecord],
    tournaments: List[TeamTournament],
) -> List[ValidationResult]:
    """
    Leave one tournament out. Each held-out tournament is evaluated with
    alpha/delta and rho estimated only from the other tournament.
    """
    seasons = sorted({m.season for m in matches})
    rows: List[ValidationResult] = []
    for test_season in seasons:
        train_seasons = {s for s in seasons if s != test_season}
        train_matches = [m for m in matches if m.season in train_seasons]
        test_matches = [m for m in matches if m.season == test_season]
        if not train_matches or not test_matches:
            continue
        ad_train = estimate_alpha_delta(tournaments, train_seasons)
        ad_train = fill_required_teams(ad_train, teams_from_matches(test_matches))
        rho_train, _ = calibrate_rho(train_matches, ad_train)
        for r in run_backtest(test_matches, ad_train, rho_train):
            rows.append(ValidationResult(
                validation_type="leave_one_tournament_out",
                train_seasons="+".join(str(s) for s in sorted(train_seasons)),
                test_season=test_season,
                rho=rho_train,
                result=r,
            ))
    return rows

def run_temporal_validation(
    matches: List[MatchRecord],
    tournaments: List[TeamTournament],
    train_season: int = 2018,
    test_season: int = 2022,
) -> List[ValidationResult]:
    """Chronological validation: train on the earlier tournament, test later."""
    train_matches = [m for m in matches if m.season == train_season]
    test_matches = [m for m in matches if m.season == test_season]
    if not train_matches or not test_matches:
        return []
    ad_train = estimate_alpha_delta(tournaments, {train_season})
    ad_train = fill_required_teams(ad_train, teams_from_matches(test_matches))
    rho_train, _ = calibrate_rho(train_matches, ad_train)
    return [
        ValidationResult(
            validation_type="temporal_2018_train_2022_test",
            train_seasons=str(train_season),
            test_season=test_season,
            rho=rho_train,
            result=r,
        )
        for r in run_backtest(test_matches, ad_train, rho_train)
    ]

def summarize_backtest(results: List[BacktestResult]) -> Tuple[float, int]:
    avg_brier = sum(r.brier for r in results) / len(results)
    dir_hits = sum(1 for r in results if r.direction_hit)
    return avg_brier, dir_hits

def summarize_validation(rows: List[ValidationResult]) -> Tuple[float, int]:
    return summarize_backtest([r.result for r in rows])

# ── Step 4: Conformal Prediction Bands ───────────────────────────────

def estimate_conformal(results: List[BacktestResult]) -> Dict[int, float]:
    """
    Compute conformal prediction interval width.
    Nonconformity score = 1 - p(actual outcome)
    The 90th percentile of these scores tells us:
      "90% of the time, the actual outcome has at least (1 - q90)
       probability under our model"
    We then use this to build prediction intervals.
    """
    scores = []
    for r in results:
        m = r.match
        if m.home_score > m.away_score:
            scores.append(1.0 - r.prob_h)
        elif m.home_score == m.away_score:
            scores.append(1.0 - r.prob_d)
        else:
            scores.append(1.0 - r.prob_a)
    scores.sort()
    n = len(scores)
    bands = {}
    for pct in [80, 90, 95]:
        idx = min(int(n * pct / 100), n - 1)
        bands[pct] = round(scores[idx], 4)
    return bands

# ── Step 5: Set Piece Ratios ─────────────────────────────────────────

def estimate_set_piece(tournaments: List[TeamTournament]):
    team_sp = defaultdict(lambda: {"xg": 0.0, "sp_xg": 0.0, "goals": 0.0})
    for t in tournaments:
        d = team_sp[t.team]
        d["xg"] += t.xg_for
        d["sp_xg"] += t.set_piece_xg
        d["goals"] += t.goals_for

    ratios = []
    for team, d in sorted(team_sp.items()):
        ratio = d["sp_xg"] / d["xg"] if d["xg"] > 0 else 0.08
        ratios.append((team, d, ratio))

    sorted_vals = sorted(r for _, _, r in ratios)
    def percentile_rank(value: float) -> float:
        if not sorted_vals:
            return 0.0
        below_or_equal = sum(1 for v in sorted_vals if v <= value)
        return below_or_equal / len(sorted_vals)

    result = []
    for team, d, ratio in ratios:
        sp_goals = round(d["goals"] * ratio, 1) if d["goals"] > 0 else 0
        pct = percentile_rank(ratio)
        if pct >= 0.90:      rank = "很高"
        elif pct >= 0.75:    rank = "高"
        elif pct >= 0.50:    rank = "中"
        else:                rank = "低"
        result.append({
            "team": team, "sp_xg_ratio": round(ratio, 4),
            "sample_percentile": round(pct, 4),
            "sp_goals_est": sp_goals,
            "total_goals": int(d["goals"]), "rank": rank,
        })
    result.sort(key=lambda x: (x["sample_percentile"], x["sp_xg_ratio"]),
                reverse=True)
    return result

# ── Step 6: Market Fusion Weights ────────────────────────────────────

def market_weights(results: List[BacktestResult]) -> Dict:
    avg_b = sum(r.brier for r in results) / len(results)
    w_m = math.exp(-avg_b) / (math.exp(-avg_b) + math.exp(-MARKET_BRIER_EST))
    return {
        "brier_model": round(avg_b, 4),
        "brier_market_est": MARKET_BRIER_EST,
        "w_model": round(w_m, 4),
        "w_market": round(1 - w_m, 4),
    }

# ── Step 7: Write Factor Tables ──────────────────────────────────────

def write_factor_tables():
    factors = [
        ("核心射手缺席", "队内最佳射手不首发", 0.88, 1.00, "★★★★"),
        ("核心门将缺席", "一门伤缺", 1.00, 1.10, "★★★★"),
        ("核心中卫缺席", "主力中卫伤缺", 1.00, 1.08, "★★★"),
        ("核心后腰缺席", "防守屏障不首发", 1.00, 1.06, "★★★"),
        ("高海拔>2000m(不适应)", "非高原国家在>2000m比赛", 0.82, 1.05, "★★★"),
        ("高海拔>2000m(适应)", "高原国家在>2000m比赛", 1.00, 1.00, "—"),
        ("高温>32°C(温带队)", "温带球队在>32°C比赛", 0.90, 1.00, "★★"),
        ("暴雨(降水>3mm/h)", "双方", 0.85, 0.85, "★★"),
        ("休息<72h", "疲劳方", 0.90, 0.92, "★★★"),
        ("休息>120h", "休息充足方", 1.04, 1.03, "★★"),
        ("长途旅行(>2000km+时差>2h)", "旅行方", 0.94, 0.94, "★★"),
        ("小组赛必须赢", "必须赢方", 1.08, 1.05, "★★★"),
        ("已出线轮换预期", "已出线方启用替补", 0.85, 0.88, "★★★"),
        ("定位球强队vs防空弱", "set_piece_ratios排名=高/很高且对手防空弱或本届定位球失球多", 1.08, 1.00, "★★★"),
        ("裁判高卡牌率", "裁判场均黄牌>4", 0.97, 0.97, "★★"),
    ]
    with open(OUT / "factor_multipliers.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["factor", "condition", "attack_multiplier",
                    "defense_multiplier", "confidence"])
        w.writerows(factors)

    interactions = [
        ("高海拔+高温", 0.93, "海拔>2000m且温度>30°C"),
        ("休息<72h+长途旅行", 0.92, "休息不足且长途旅行"),
        ("核心门将缺席+核心中卫缺席", 1.05, "防线核心同时缺席(对方λ额外×1.05)"),
    ]
    with open(OUT / "interaction_multipliers.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["combo", "extra_multiplier", "description"])
        w.writerows(interactions)
    return factors, interactions

def write_team_aliases(alpha_delta: Dict[str, Tuple[float, float]]) -> int:
    """Write a lookup table so Chinese reports and source feeds map cleanly."""
    rows = []
    seen_sources = set()
    for canonical in sorted(alpha_delta.keys()):
        aliases = TEAM_ALIAS_GROUPS.get(canonical, [])
        if canonical not in seen_sources:
            rows.append([canonical, canonical, "canonical"])
            seen_sources.add(canonical)
        for alias in aliases:
            if alias in seen_sources:
                continue
            rows.append([alias, canonical, "alias"])
            seen_sources.add(alias)
    with open(OUT / "team_aliases.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["source_name", "canonical_team", "type"])
        w.writerows(rows)
    return len(rows)

def preserve_calibration_updates() -> int:
    """
    Keep calibration history append-only. Existing rows are widened to the v2
    schema instead of being overwritten by a parameter rebuild.
    """
    path = OUT / "calibration_updates.csv"
    existing = []
    if path.exists() and path.stat().st_size > 0:
        with open(path, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            if reader.fieldnames:
                existing = list(reader)

    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CALIBRATION_COLUMNS, lineterminator="\n")
        writer.writeheader()
        for row in existing:
            writer.writerow({col: row.get(col, "") for col in CALIBRATION_COLUMNS})
    return len(existing)

def write_validation_results(path: Path, rows: List[ValidationResult]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["validation_type", "train_seasons", "test_season", "rho",
                    "season", "match_id", "stage", "home", "away",
                    "home_score", "away_score", "lam_h", "lam_a",
                    "prob_h", "prob_d", "prob_a", "brier",
                    "direction_hit"])
        for row in rows:
            r = row.result
            m = r.match
            w.writerow([row.validation_type, row.train_seasons, row.test_season,
                        row.rho, m.season, m.match_id, m.stage,
                        m.home_team, m.away_team, m.home_score, m.away_score,
                        round(r.lam_h, 3), round(r.lam_a, 3),
                        round(r.prob_h, 4), round(r.prob_d, 4),
                        round(r.prob_a, 4), round(r.brier, 4),
                        1 if r.direction_hit else 0])

# ── Step 8: Self-Evolution Formulas ──────────────────────────────────

def write_self_evolution():
    """Write the self-evolution guide for GPT-5.5."""
    content = """# 赛后自进化更新步骤

## 每场比赛后执行

### 1. 更新 Elo / 球队强度
新强度估计（指数移动平均）：
  α_new = α_old + 0.15 × (log(实际进球+0.5) − log(预期进球+0.5))
  δ_new = δ_old + 0.15 × (log(对手进球+0.5) − log(对手预期进球+0.5))

其中预期进球 λ 来自赛前模型。δ 的定义是 log(对手进球/xGA融合失球 ÷ baseline)，
δ 上升表示防守变差，δ 下降表示防守变好。

### 2. 更新市场融合权重
每 4 场比赛后：
  - 计算这 4 场的 Brier_model 和 Brier_market
  - w_model = exp(−Brier_model) / (exp(−Brier_model) + exp(−Brier_market))
  - w_market = 1 − w_model
  - 写入 calibration_updates.csv

### 3. 更新 Conformal 区间
每 8 场比赛后：
  - 重新计算 nonconformity scores = 1 − p(实际结果)
  - 取 80/90/95 分位数更新 conformal_band.csv
  - 输出为预测集合阈值，不再写成普通概率置信区间

### 4. 记录偏差类型
每场比赛后，在 calibration_updates.csv 记录：
  - 预测概率 vs 实际结果
  - 偏差幅度
  - 可能的偏差原因（早进球/红牌/阵容变化/战术克制/随机性）

### 5. 衰减旧数据
超过 20 场比赛的历史数据权重衰减为 0.5。
"""
    with open(OUT / "self_evolution_guide.md", "w", encoding="utf-8") as f:
        f.write(content)
    return content

# ── Main ─────────────────────────────────────────────────────────────

def main():
    print("=" * 60)
    print("V2 世界杯预测模型 — 参数估计")
    print("=" * 60)

    # Load
    print("\n[1] 加载数据...")
    matches = load_matches()
    tournaments = load_team_tournaments()
    teams_2026 = load_2026_teams()
    print(f"  {len(matches)} 场比赛 (2018/2022)")
    print(f"  {len(tournaments)} 条球队赛事记录")
    print(f"  {len(teams_2026)} 支 2026 参赛队")

    # Step 1: Alpha/Delta
    print("\n[2] 估计攻击/防守分解 (α/δ)...")
    alpha_delta_hist = estimate_alpha_delta(tournaments)
    print(f"  从 2018/2022 估计了 {len(alpha_delta_hist)} 队")

    # Top/Bottom
    ranked = sorted(alpha_delta_hist.items(),
                    key=lambda kv: kv[1][0] - kv[1][1], reverse=True)
    print("  Top 5 净强度(α−δ):")
    for team, (a, d) in ranked[:5]:
        print(f"    {team}: α={a:+.3f}, δ={d:+.3f}, net={a-d:+.3f}")
    print("  Bottom 5:")
    for team, (a, d) in ranked[-5:]:
        print(f"    {team}: α={a:+.3f}, δ={d:+.3f}, net={a-d:+.3f}")

    # Fill 2026 teams
    alpha_delta = fill_2026_teams(alpha_delta_hist, teams_2026)
    print(f"  包含 2026 新球队共 {len(alpha_delta)} 队")

    # Step 2: Leakage-safe validation
    print("\n[3] 无泄漏验证...")
    blocked_rows = run_blocked_validation(matches, tournaments)
    temporal_rows = run_temporal_validation(matches, tournaments)
    validation_rows = temporal_rows if temporal_rows else blocked_rows
    validation_results = [row.result for row in validation_rows]
    val_brier, val_hits = summarize_backtest(validation_results)
    blocked_brier, blocked_hits = summarize_validation(blocked_rows)
    print(f"  留一届世界杯验证: Brier={blocked_brier:.4f}, "
          f"方向={blocked_hits}/{len(blocked_rows)}={blocked_hits/len(blocked_rows):.1%}")
    if temporal_rows:
        temporal_brier, temporal_hits = summarize_validation(temporal_rows)
        print(f"  2018→2022时间验证: Brier={temporal_brier:.4f}, "
              f"方向={temporal_hits}/{len(temporal_rows)}={temporal_hits/len(temporal_rows):.1%}")
    print(f"  市场融合/Conformal 使用: {validation_rows[0].validation_type}")

    # Step 3: Final rho calibration for 2026 forward predictions
    print("\n[4] 校准 2026 前瞻 Dixon-Coles ρ...")
    rho, rho_briers = calibrate_rho(matches, alpha_delta)
    print(f"  前瞻最优 ρ = {rho}")
    for i, b in enumerate(rho_briers):
        cand = RHO_GRID[i]
        marker = " ←" if abs(cand - rho) < 0.01 else ""
        print(f"    ρ={cand:+5.2f}: Brier={b:.4f}{marker}")

    # Step 4: In-sample diagnostics only
    print("\n[5] 样本内诊断（不作为模型表现引用）...")
    results = run_backtest(matches, alpha_delta, rho)
    avg_brier, dir_hits = summarize_backtest(results)
    print(f"  样本内 Brier Score: {avg_brier:.4f}")
    print(f"  样本内方向命中率: {dir_hits}/{len(results)} = {dir_hits/len(results):.1%}")

    # By tournament
    for season in [2018, 2022]:
        sr = [r for r in results if r.match.season == season]
        sb = sum(r.brier for r in sr) / len(sr)
        sh = sum(1 for r in sr if r.direction_hit)
        print(f"    {season}: Brier={sb:.4f}, 方向={sh}/{len(sr)}={sh/len(sr):.1%}")

    # Step 5: Conformal
    print("\n[6] Conformal 预测集合...")
    bands = estimate_conformal(validation_results)
    for pct, width in bands.items():
        coverage = f"{1-width:.1%}"
        print(f"  {pct}%: 预测集合纳入概率 >= {coverage} 的结果")

    # Step 6: Set piece
    print("\n[7] 定位球比例...")
    sp = estimate_set_piece(tournaments)
    top5 = sp[:5]
    for t in top5:
        print(f"  {t['team']}: {t['sp_xg_ratio']:.1%}, "
              f"样本分位={t['sample_percentile']:.0%} ({t['rank']})")

    # Step 7: Market weights
    print("\n[8] 市场融合权重...")
    mw = market_weights(validation_results)
    print(f"  w_model={mw['w_model']:.3f}, w_market={mw['w_market']:.3f}")

    # ── Write All Files ──────────────────────────────────────────────

    print("\n" + "=" * 60)
    print("写入 data/model/")
    print("=" * 60)

    # team_alpha_delta.csv
    with open(OUT / "team_alpha_delta.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["team", "alpha", "delta", "net_strength",
                    "confederation", "in_2018_or_2022"])
        for team in sorted(alpha_delta.keys()):
            a, d = alpha_delta[team]
            in_hist = 1 if team in alpha_delta_hist else 0
            w.writerow([team, a, d, round(a - d, 4),
                        confederation(team), in_hist])
    print(f"  ✓ team_alpha_delta.csv ({len(alpha_delta)} teams)")

    # dixon_coles_rho.csv
    with open(OUT / "dixon_coles_rho.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["parameter", "value", "description"])
        w.writerow(["rho", rho, "Dixon-Coles low-scoring correlation for forward predictions"])
        w.writerow(["baseline_goals", BASELINE, "World Cup avg goals/team/match"])
        w.writerow(["home_advantage_log", HOME_ADV_LOG,
                    "Home advantage in log-space (~+25% goals)"])
        w.writerow(["min_dc_tau", MIN_DC_TAU,
                    "Lower bound for Dixon-Coles tau to prevent negative mass"])
        w.writerow(["shrink_k", SHRINK_K,
                    "Regularization: matches for full weight"])
        w.writerow(["xg_weight", XG_WEIGHT, "Blend weight on xG vs actual goals"])
        w.writerow(["lambda_formula", "BASELINE * exp(alpha_for + delta_against + location + factor_log)",
                    "delta is goals/xGA-against log ratio; negative means strong defense"])
    print(f"  ✓ dixon_coles_rho.csv")

    # conformal_band.csv
    with open(OUT / "conformal_band.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["confidence_pct", "nonconformity_threshold",
                    "prediction_set_min_probability", "interpretation",
                    "n_validation_matches", "validation_source"])
        for pct in [80, 90, 95]:
            p_min = round(1 - bands[pct], 4)
            w.writerow([
                pct, bands[pct], p_min,
                f"Include outcomes with model probability >= {p_min:.0%} for {pct}% conformal coverage",
                len(validation_results), validation_rows[0].validation_type,
            ])
    print(f"  ✓ conformal_band.csv")

    # state_transitions.csv
    transitions = [
        ("goal_0_15", 0.88, 1.18, 1.12, 0.90, "0-15'进球"),
        ("goal_16_30", 0.90, 1.15, 1.10, 0.92, "16-30'进球"),
        ("goal_31_60", 0.92, 1.12, 1.08, 0.94, "31-60'进球"),
        ("goal_61_75", 0.94, 1.08, 1.05, 0.96, "61-75'进球"),
        ("goal_76_plus", 0.96, 1.04, 1.02, 0.98, "76'+进球"),
        ("red_card_10_men", 0.65, 1.20, 0.65, 1.20, "一方红牌"),
    ]
    with open(OUT / "state_transitions.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["trigger", "lam_leading_mul", "lam_trailing_mul",
                    "lam_trailing_response", "lam_leading_concede",
                    "description"])
        w.writerows(transitions)
    print(f"  ✓ state_transitions.csv")

    # set_piece_ratios.csv
    with open(OUT / "set_piece_ratios.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["team", "sp_xg_ratio", "sample_percentile", "sp_goals_est",
                    "total_goals", "rank"])
        for r in sp:
            w.writerow([r["team"], r["sp_xg_ratio"], r["sample_percentile"],
                        r["sp_goals_est"], r["total_goals"], r["rank"]])
    print(f"  ✓ set_piece_ratios.csv ({len(sp)} teams)")

    # Factors
    write_factor_tables()
    print(f"  ✓ factor_multipliers.csv")
    print(f"  ✓ interaction_multipliers.csv")

    alias_rows = write_team_aliases(alpha_delta)
    print(f"  ✓ team_aliases.csv ({alias_rows} aliases)")

    # market_fusion_weights.csv
    with open(OUT / "market_fusion_weights.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["parameter", "value", "description"])
        w.writerow(["brier_model", mw["brier_model"],
                    f"Model Brier from {validation_rows[0].validation_type}"])
        w.writerow(["brier_market_est", mw["brier_market_est"],
                    "Prior estimate until enough closing-odds history is collected"])
        w.writerow(["w_model", mw["w_model"],
                    "Model weight in Bayesian fusion"])
        w.writerow(["w_market", mw["w_market"],
                    "Market weight in Bayesian fusion"])
        w.writerow(["update_cadence", 4,
                    "Matches between weight recalculation"])
        w.writerow(["validation_source", validation_rows[0].validation_type,
                    "Leakage-safe validation source for brier_model"])
        w.writerow(["n_validation_matches", len(validation_results),
                    "Validation matches used for brier_model"])
    print(f"  ✓ market_fusion_weights.csv")

    # goalkeeper_adjustment.csv (template — populated from FBref Big5)
    with open(OUT / "goalkeeper_adjustment.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["team", "goalkeeper_name", "psxg_ga_per90",
                    "status", "opponent_lam_multiplier",
                    "data_source"])
        w.writerow(["# 示例", "Alisson", "+0.15", "starter",
                    "1.00", "FBref 2025-26"])
        w.writerow(["# 填充说明",
                    "从 data/world_cup_2026_players_big5_fbref_kaggle_last4_aggregate.csv",
                    "提取门将的 PSxG-GA/90",
                    "opponent_lam_multiplier = 1 + (delta_psxg_ga × 0.015)",
                    ""])
    print(f"  ✓ goalkeeper_adjustment.csv (template)")

    # calibration_updates.csv (append-only tracking)
    preserved_rows = preserve_calibration_updates()
    print(f"  ✓ calibration_updates.csv (preserved {preserved_rows} rows)")

    # validation/backtest outputs
    write_validation_results(OUT / "backtest_results.csv", blocked_rows)
    print(f"  ✓ backtest_results.csv ({len(blocked_rows)} validation rows)")
    write_validation_results(OUT / "temporal_validation_results.csv", temporal_rows)
    print(f"  ✓ temporal_validation_results.csv ({len(temporal_rows)} rows)")

    with open(OUT / "in_sample_diagnostics.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["season", "match_id", "stage", "home", "away",
                    "home_score", "away_score", "lam_h", "lam_a",
                    "prob_h", "prob_d", "prob_a", "brier",
                    "direction_hit"])
        for r in results:
            m = r.match
            w.writerow([m.season, m.match_id, m.stage,
                        m.home_team, m.away_team,
                        m.home_score, m.away_score,
                        round(r.lam_h, 3), round(r.lam_a, 3),
                        round(r.prob_h, 4), round(r.prob_d, 4),
                        round(r.prob_a, 4), round(r.brier, 4),
                        1 if r.direction_hit else 0])
    print(f"  ✓ in_sample_diagnostics.csv ({len(results)} rows)")

    with open(OUT / "model_validation_summary.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["metric", "value", "description"])
        w.writerow(["blocked_brier", round(blocked_brier, 4),
                    "Leave-one-tournament-out Brier"])
        w.writerow(["blocked_direction_hit_rate", round(blocked_hits / len(blocked_rows), 4),
                    "Leave-one-tournament-out 1X2 hit rate"])
        if temporal_rows:
            temporal_brier, temporal_hits = summarize_validation(temporal_rows)
            w.writerow(["temporal_brier", round(temporal_brier, 4),
                        "2018 train, 2022 test Brier"])
            w.writerow(["temporal_direction_hit_rate", round(temporal_hits / len(temporal_rows), 4),
                        "2018 train, 2022 test 1X2 hit rate"])
        w.writerow(["in_sample_brier", round(avg_brier, 4),
                    "Diagnostics only; do not quote as validation"])
        w.writerow(["in_sample_direction_hit_rate", round(dir_hits / len(results), 4),
                    "Diagnostics only; do not quote as validation"])
    print(f"  ✓ model_validation_summary.csv")

    # Self-evolution guide
    write_self_evolution()
    print(f"  ✓ self_evolution_guide.md")

    # ── Summary ──────────────────────────────────────────────────────

    print("\n" + "=" * 60)
    print("完成！GPT-5.5 核心参数速查：")
    print(f"  λ_A = {BASELINE} × exp(α_A + δ_B + {HOME_ADV_LOG} + Σfactor_log)")
    print(f"  λ_B = {BASELINE} × exp(α_B + δ_A + Σfactor_log)")
    print(f"  ρ = {rho}")
    print(f"  Conformal: 90%预测集合阈值 P(outcome) ≥ {1-bands[90]:.0%}")
    print(f"  w_model = {mw['w_model']:.3f}, w_market = {mw['w_market']:.3f}")
    print(f"  方向命中率(验证) = {val_hits/len(validation_results):.1%}")
    print(f"  Brier Score(验证) = {val_brier:.4f}")
    print("=" * 60)


if __name__ == "__main__":
    main()
