"""Point-in-time Isolation Forest scoring over aggregated daily series."""

from __future__ import annotations

import math
from statistics import median
from typing import Any

from src.anomaly.features import GROUP_KEYS
from src.anomaly.statistical import StatisticalConfig, _candidate


RANDOM_STATE = 42


def _feature(cost: float, prior_costs: list[float], epsilon: float,
             window: int) -> list[float]:
    """Build log-cost and prior-relative-change features using no future values."""
    baseline = median(prior_costs[-window:]) if prior_costs else None
    relative_change = 0.0 if baseline is None else (cost - baseline) / max(abs(baseline), epsilon)
    return [math.log1p(max(cost, 0.0)), relative_change]


def score_isolation_forest(
    rows: list[dict[str, Any]],
    config: StatisticalConfig,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Fit on earlier observations and score one date at a time within each cohort.

    ``HistoryCount`` is the number of observed daily periods before a date.
    The first observed period has no prior-relative-change feature, so the model
    needs at least ``config.min_history`` usable vectors from later historical
    periods. All dates, including normal scores, receive a status row.
    """
    dimensions = GROUP_KEYS + tuple(
        key for key in ("SubAccountId", "RegionId") if any(key in row for row in rows)
    ) + ("ChargeCategory",)
    groups: dict[tuple[Any, ...], list[dict[str, Any]]] = {}
    for row in rows:
        groups.setdefault(tuple(row.get(key, "Usage") for key in dimensions), []).append(row)

    found: list[dict[str, Any]] = []
    statuses: list[dict[str, Any]] = []
    for key, series in groups.items():
        series.sort(key=lambda row: row["Date"])
        prior_costs: list[float] = []
        prior_features: list[list[float]] = []
        for row in series:
            observed = float(row["ObservedCost"])
            history_count = len(prior_costs)
            if history_count < config.min_history or len(prior_features) < config.min_history:
                statuses.append({
                    **dict(zip(dimensions, key)),
                    "Date": row["Date"],
                    "Status": "insufficient_history",
                    "HistoryCount": history_count,
                    "TrainingCount": len(prior_features),
                    "Reason": (f"requires {config.min_history} prior training observations; "
                               f"has {len(prior_features)}"),
                })
            else:
                # Import only when there is enough data to actually fit a model.
                try:
                    from sklearn.ensemble import IsolationForest
                except ImportError as exc:  # pragma: no cover - environment dependent
                    raise RuntimeError(
                        "Isolation Forest requires the declared scikit-learn dependency"
                    ) from exc

                model = IsolationForest(random_state=RANDOM_STATE, contamination="auto")
                model.fit(prior_features)
                train_scores = -model.score_samples(prior_features)
                score_mean = float(train_scores.mean())
                score_std = float(train_scores.std())
                current_feature = _feature(observed, prior_costs, config.baseline_epsilon, config.window)
                current_score = float(-model.score_samples([current_feature])[0])
                standardized_score = ((current_score - score_mean) /
                                      max(score_std, config.baseline_epsilon))
                is_anomaly = standardized_score >= config.threshold
                status = "anomaly" if is_anomaly else "normal"
                statuses.append({
                    **dict(zip(dimensions, key)),
                    "Date": row["Date"],
                    "Status": status,
                    "HistoryCount": history_count,
                    "TrainingCount": len(prior_features),
                    "AnomalyScore": standardized_score,
                    "Threshold": config.threshold,
                })
                if is_anomaly:
                    expected = median(prior_costs[-config.window:])
                    candidate = _candidate(
                        row, expected, standardized_score, "isolation_forest", config,
                        "Point-in-time Isolation Forest score exceeded the threshold calibrated on prior training scores.",
                    )
                    if candidate:
                        candidate["HistoryCount"] = history_count
                        candidate["TrainingCount"] = len(prior_features)
                        found.append(candidate)

            # A point becomes history only after it has been classified.
            if prior_costs:
                prior_features.append(_feature(observed, prior_costs,
                                               config.baseline_epsilon, config.window))
            prior_costs.append(observed)
    return found, statuses
