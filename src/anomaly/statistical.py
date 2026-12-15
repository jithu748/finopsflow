"""Prior-only robust rolling statistical anomaly detectors."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
import math
from statistics import median
from typing import Any

from src.anomaly.features import GROUP_KEYS


@dataclass(frozen=True)
class StatisticalConfig:
    min_history: int = 7
    window: int = 30
    threshold: float = 3.5
    min_absolute_impact: float = 1.0
    min_percentage_impact: float = 50.0
    baseline_epsilon: float = 1e-9


def _percent_delta(observed: float, expected: float, epsilon: float) -> float | None:
    return (observed - expected) / abs(expected) * 100.0 if abs(expected) > epsilon else None


def _severity(score: float) -> str:
    return "high" if score >= 6 else "medium" if score >= 4.5 else "low"


def _candidate(row: dict[str, Any], expected: float, score: float, method: str,
               config: StatisticalConfig, explanation: str) -> dict[str, Any] | None:
    observed = row["ObservedCost"]
    delta = observed - expected
    percent = _percent_delta(observed, expected, config.baseline_epsilon)
    if delta < config.min_absolute_impact:
        return None
    if percent is not None and percent < config.min_percentage_impact:
        return None
    result = {"Provider": row["Provider"], "ServiceName": row["ServiceName"],
              "BillingCurrency": row["BillingCurrency"], "Date": row["Date"],
              "ObservedCost": observed, "ExpectedCost": expected, "AbsoluteDelta": delta,
              "PercentageDelta": percent, "AnomalyScore": score,
              "DetectionMethod": method, "Severity": _severity(score),
              "Explanation": explanation}
    for key in ("SubAccountId", "RegionId"):
        if key in row:
            result[key] = row[key]
    return result


def score_statistical(rows: list[dict[str, Any]], config: StatisticalConfig,
                      method: str = "mad") -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Score daily rows using only earlier observations in each cohort."""
    if method not in {"mad", "iqr"}:
        raise ValueError("method must be 'mad' or 'iqr'")
    dimensions = GROUP_KEYS + tuple(k for k in ("SubAccountId", "RegionId") if any(k in r for r in rows)) + ("ChargeCategory",)
    groups: dict[tuple[Any, ...], list[dict[str, Any]]] = {}
    for row in rows:
        key = tuple(row.get(k, "Usage") for k in dimensions)
        groups.setdefault(key, []).append(row)
    anomalies: list[dict[str, Any]] = []
    statuses: list[dict[str, Any]] = []
    for key, series in groups.items():
        series.sort(key=lambda r: r["Date"])
        history: list[float] = []
        for row in series:
            if len(history) < config.min_history:
                statuses.append({**dict(zip(dimensions, key)), "Date": row["Date"],
                                 "Status": "insufficient_history", "HistoryCount": len(history),
                                 "Reason": f"requires {config.min_history} prior observations"})
                history.append(float(row["ObservedCost"]))
                continue
            prior = history[-config.window:]
            center = median(prior)
            if method == "mad":
                mad = median([abs(v - center) for v in prior])
                if mad <= config.baseline_epsilon:
                    # For a constant baseline use the impact gates and a transparent zero-MAD score.
                    scale = max(abs(center) * 0.01, config.baseline_epsilon)
                    score = abs(row["ObservedCost"] - center) / scale
                    explanation = "Prior MAD is zero; deviation scaled by baseline epsilon/floor."
                else:
                    score = 0.67448975 * (row["ObservedCost"] - center) / mad
                    explanation = "Robust z-score against prior rolling median and MAD."
                threshold = config.threshold
            else:
                ordered = sorted(prior)
                q1, q3 = _quantile(ordered, .25), _quantile(ordered, .75)
                spread = q3 - q1
                scale = spread if spread > config.baseline_epsilon else max(abs(center) * .01, config.baseline_epsilon)
                score = (row["ObservedCost"] - center) / scale
                threshold = config.threshold
                explanation = "Deviation against prior rolling median and interquartile range."
            if score >= threshold:
                candidate = _candidate(row, center, score, method, config, explanation)
                if candidate:
                    anomalies.append(candidate)
            history.append(float(row["ObservedCost"]))
    return anomalies, statuses


def _quantile(values: list[float], fraction: float) -> float:
    if len(values) == 1:
        return values[0]
    position = (len(values) - 1) * fraction
    lower = math.floor(position)
    upper = math.ceil(position)
    return values[lower] + (values[upper] - values[lower]) * (position - lower)
