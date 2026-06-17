#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Summarize rolling prediction calibration from completed ledger rows."""

from __future__ import annotations

import argparse
import math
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


def to_float(value: Any) -> float | None:
    text = clean(value)
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def parse_score(value: Any) -> tuple[int, int] | None:
    text = clean(value)
    if "-" not in text and ":" not in text:
        return None
    sep = "-" if "-" in text else ":"
    left, right = text.split(sep, 1)
    try:
        return int(left.strip()), int(right.strip())
    except ValueError:
        return None


def outcome_code(score: tuple[int, int]) -> str:
    if score[0] > score[1]:
        return "A"
    if score[0] < score[1]:
        return "B"
    return "D"


def yes_rate(series: pd.Series) -> tuple[int, float | None]:
    valid = series.astype(str).isin(["是", "否"])
    if not valid.any():
        return 0, None
    return int(valid.sum()), float(series.loc[valid].eq("是").mean())


def mean_numeric(series: pd.Series) -> float | None:
    values = pd.to_numeric(series, errors="coerce").dropna()
    if values.empty:
        return None
    return float(values.mean())


def market_brier(row: pd.Series) -> float | None:
    score = parse_score(row.get("actual_score"))
    if score is None:
        return None
    probs = [
        to_float(row.get("market_prob_a")),
        to_float(row.get("market_prob_draw")),
        to_float(row.get("market_prob_b")),
    ]
    if any(value is None for value in probs):
        return None
    if sum(float(value) for value in probs if value is not None) <= 0:
        return None
    actual = outcome_code(score)
    target = [1.0 if actual == "A" else 0.0, 1.0 if actual == "D" else 0.0, 1.0 if actual == "B" else 0.0]
    return sum((float(prob) - tgt) ** 2 for prob, tgt in zip(probs, target))


def market_hit(row: pd.Series) -> str:
    score = parse_score(row.get("actual_score"))
    if score is None:
        return ""
    probs = [
        to_float(row.get("market_prob_a")),
        to_float(row.get("market_prob_draw")),
        to_float(row.get("market_prob_b")),
    ]
    if any(value is None for value in probs):
        return ""
    labels = ["A", "D", "B"]
    pick = labels[max(range(3), key=lambda idx: float(probs[idx]))]
    return "是" if pick == outcome_code(score) else "否"


def softmax_weights(model_brier: float | None, market_brier_value: float | None) -> tuple[float | None, float | None]:
    if model_brier is None or market_brier_value is None:
        return None, None
    model_score = math.exp(-model_brier)
    market_score = math.exp(-market_brier_value)
    total = model_score + market_score
    return model_score / total, market_score / total


def latest_per_match(evaluation: pd.DataFrame) -> pd.DataFrame:
    return (
        evaluation.sort_values(["match", "row_index"])
        .groupby(["match"], as_index=False, group_keys=False)
        .tail(1)
    )


def summarize_scope(name: str, frame: pd.DataFrame) -> dict[str, Any]:
    top3_hit = frame["hit_main_score_eval"].eq("是") | frame["hit_secondary_score_eval"].eq("是")
    n_1x2, hit_1x2 = yes_rate(frame["hit_1x2_eval"])
    n_ou, hit_ou = yes_rate(frame["hit_over_under_eval"])
    n_handicap, hit_handicap = yes_rate(frame["hit_handicap_eval"])
    n_win2, hit_win2 = yes_rate(frame["hit_favorite_win_by_2_plus_eval"])
    model_brier = mean_numeric(frame["brier_3way_eval"])
    market_brier_value = mean_numeric(frame["market_brier_eval"])
    w_model, w_market = softmax_weights(model_brier, market_brier_value)

    return {
        "scope": name,
        "n_predictions": len(frame),
        "n_matches": frame["match"].nunique(),
        "model_brier": round(model_brier, 4) if model_brier is not None else "",
        "market_brier": round(market_brier_value, 4) if market_brier_value is not None else "",
        "model_brier_advantage": round(market_brier_value - model_brier, 4)
        if model_brier is not None and market_brier_value is not None
        else "",
        "w_model_softmax": round(w_model, 4) if w_model is not None else "",
        "w_market_softmax": round(w_market, 4) if w_market is not None else "",
        "n_1x2": n_1x2,
        "hit_1x2_rate": round(hit_1x2, 4) if hit_1x2 is not None else "",
        "hit_main_score_rate": round(frame["hit_main_score_eval"].eq("是").mean(), 4) if len(frame) else "",
        "hit_top3_score_rate": round(top3_hit.mean(), 4) if len(frame) else "",
        "n_over_under": n_ou,
        "hit_over_under_rate": round(hit_ou, 4) if hit_ou is not None else "",
        "n_handicap": n_handicap,
        "hit_handicap_rate": round(hit_handicap, 4) if hit_handicap is not None else "",
        "n_favorite_win_by_2_plus": n_win2,
        "hit_favorite_win_by_2_plus_rate": round(hit_win2, 4) if hit_win2 is not None else "",
        "margin_cluster_brier": round(mean_numeric(frame["margin_cluster_brier_eval"]), 4)
        if mean_numeric(frame["margin_cluster_brier_eval"]) is not None
        else "",
        "avg_abs_margin_error": round(pd.to_numeric(frame["score_margin_error_eval"], errors="coerce").abs().mean(), 4),
        "avg_abs_total_goals_error": round(pd.to_numeric(frame["total_goals_error_eval"], errors="coerce").abs().mean(), 4),
    }


def confidence_summary(frame: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for grade, group in frame.groupby("confidence", dropna=False):
        grade_text = clean(grade) or "未记录"
        n_1x2, hit_1x2 = yes_rate(group["hit_1x2_eval"])
        top3_hit = group["hit_main_score_eval"].eq("是") | group["hit_secondary_score_eval"].eq("是")
        rows.append(
            {
                "confidence": grade_text,
                "n": len(group),
                "avg_confidence_score": round(mean_numeric(group["confidence_score"]) or 0.0, 2)
                if mean_numeric(group["confidence_score"]) is not None
                else "",
                "n_1x2": n_1x2,
                "hit_1x2_rate": round(hit_1x2, 4) if hit_1x2 is not None else "",
                "hit_top3_score_rate": round(float(top3_hit.mean()), 4) if len(group) else "",
                "avg_brier": round(mean_numeric(group["brier_3way_eval"]), 4)
                if mean_numeric(group["brier_3way_eval"]) is not None
                else "",
            }
        )
    order = {"A": 0, "B+": 1, "B": 2, "B-": 3, "C+": 4, "C": 5, "D": 6, "未记录": 99}
    return pd.DataFrame(rows).sort_values("confidence", key=lambda s: s.map(order).fillna(98))


def load_joined(evaluation_path: Path, ledger_path: Path) -> pd.DataFrame:
    evaluation = pd.read_csv(evaluation_path, dtype=str).fillna("")
    evaluation["row_index"] = pd.to_numeric(evaluation["row_index"], errors="coerce").astype("Int64")
    ledger = pd.read_csv(ledger_path, dtype=str).fillna("").reset_index().rename(columns={"index": "row_index"})
    keep_cols = [
        "row_index",
        "confidence",
        "confidence_score",
        "market_prob_a",
        "market_prob_draw",
        "market_prob_b",
        "model_version",
        "validation_source",
        "actual_score",
    ]
    joined = evaluation.merge(ledger[[col for col in keep_cols if col in ledger.columns]], on="row_index", how="left", suffixes=("", "_ledger"))
    if "actual_score_ledger" in joined.columns:
        joined["actual_score"] = joined["actual_score"].where(joined["actual_score"].astype(str).str.strip() != "", joined["actual_score_ledger"])
    joined["market_brier_eval"] = joined.apply(market_brier, axis=1)
    joined["market_hit_eval"] = joined.apply(market_hit, axis=1)
    return joined


def recommendation(summary: pd.DataFrame, latest: pd.DataFrame) -> list[str]:
    latest_row = summary.loc[summary["scope"].eq("latest_prediction_per_match")].iloc[0]
    notes: list[str] = []
    n_matches = int(latest_row["n_matches"])
    model_advantage = to_float(latest_row["model_brier_advantage"])
    if n_matches < 8:
        notes.append("样本少于8场，只允许做闸门和信心校准，不做大幅参数迁移。")
    if model_advantage is not None:
        if model_advantage > 0.03:
            notes.append("最新每场一条样本中模型Brier优于市场，可保留轻微模型权重优势。")
        elif model_advantage < -0.03:
            notes.append("最新每场一条样本中市场Brier优于模型，下一次预测应下调模型权重或提高市场修正权重。")
        else:
            notes.append("模型与市场Brier差距不足3pp，融合权重维持现状，优先靠首发和盘口漂移触发重跑。")
    top3_rate = to_float(latest_row["hit_top3_score_rate"])
    if top3_rate is not None and top3_rate < 0.35:
        notes.append("Top3比分命中偏低，继续保留主比分+两个次选比分，不扩大候选数量，但要增加比分簇校准。")
    ou_rate = to_float(latest_row["hit_over_under_rate"])
    if ou_rate is not None and ou_rate < 0.50:
        notes.append("大小球命中低于50%，大球必须有早进球/高效转换/防线失控脚本支撑，不能只看水位。")
    handicap_rate = to_float(latest_row["hit_handicap_rate"])
    if handicap_rate is not None and handicap_rate < 0.50:
        notes.append("让球命中低于50%，深盘热门需要终结质量和领先后继续压制证据，不能只按控球优势。")
    if latest["confidence"].isin(["A", "B+", "B"]).any():
        strong = latest.loc[latest["confidence"].isin(["A", "B+", "B"])]
        n_1x2, hit_1x2 = yes_rate(strong["hit_1x2_eval"])
        if hit_1x2 is not None and hit_1x2 < 0.60:
            notes.append("B级以上样本命中不足，后续只有pmax、市场、Top比分差距和Conformal同时支持才升到B+以上。")
    return notes


def write_report(path: Path, summary: pd.DataFrame, confidence: pd.DataFrame, notes: list[str]) -> None:
    now = datetime.now(BJ_TZ).strftime("%Y-%m-%d %H:%M:%S %Z")
    lines = [
        "# 滚动预测校准摘要",
        "",
        f"- 生成时间：{now}",
        "- 口径：每场保留最新一条预测作为当前模型质量判断；全部历史版本只用于排查迭代过程。",
        "- 样本说明：当前完赛样本仍少，结论用于约束信心和触发重跑，不作为大幅改参的唯一依据。",
        "",
        "## 汇总指标",
        "",
        summary.to_markdown(index=False),
        "",
        "## 信心等级校准",
        "",
        confidence.to_markdown(index=False),
        "",
        "## 下一轮执行规则",
        "",
    ]
    lines.extend(f"- {note}" for note in notes)
    lines.extend(
        [
            "",
            "## 结论",
            "",
            "当前阶段提高准确率的核心不是抬高口头信心，而是把首发、盘口漂移、比分簇和赛后Brier校准变成硬闸门。信心等级只有在数据同时收敛时才上调。",
            "",
        ]
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evaluation", default="data/prediction_evaluation_latest.csv")
    parser.add_argument("--ledger", default="data/prediction_ledger.csv")
    parser.add_argument("--summary-output", default="data/model/rolling_prediction_calibration_summary.csv")
    parser.add_argument("--confidence-output", default="data/model/confidence_calibration_latest.csv")
    parser.add_argument("--report-output", default="reports/rolling_prediction_calibration_summary.md")
    args = parser.parse_args()

    joined = load_joined(Path(args.evaluation), Path(args.ledger))
    if joined.empty:
        raise SystemExit("no completed predictions found")

    latest = latest_per_match(joined)
    recent4 = latest.sort_values(["date", "row_index"]).tail(4)
    summary = pd.DataFrame(
        [
            summarize_scope("all_completed_prediction_versions", joined),
            summarize_scope("latest_prediction_per_match", latest),
            summarize_scope("recent_4_latest_predictions", recent4),
        ]
    )
    confidence = confidence_summary(latest)
    notes = recommendation(summary, latest)

    summary_path = Path(args.summary_output)
    confidence_path = Path(args.confidence_output)
    report_path = Path(args.report_output)
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    confidence_path.parent.mkdir(parents=True, exist_ok=True)
    summary.to_csv(summary_path, index=False, encoding="utf-8")
    confidence.to_csv(confidence_path, index=False, encoding="utf-8")
    write_report(report_path, summary, confidence, notes)

    print(f"wrote summary -> {summary_path}")
    print(f"wrote confidence calibration -> {confidence_path}")
    print(f"wrote report -> {report_path}")
    print(summary.to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
