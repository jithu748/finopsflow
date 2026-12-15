from datetime import date, timedelta
import importlib.util
import sys
import types

import pytest

from src.anomaly.isolation_forest import score_isolation_forest
from src.anomaly.statistical import StatisticalConfig


class Scores(list):
    def mean(self):
        return sum(self) / len(self) if self else 0.0
    def std(self):
        if not self:
            return 0.0
        center = self.mean()
        return (sum((value - center) ** 2 for value in self) / len(self)) ** 0.5
    def __neg__(self):
        return Scores(-value for value in self)


def fake_sklearn(monkeypatch, fitted=None):
    class FakeIsolationForest:
        def __init__(self, *, random_state, contamination):
            assert random_state == 42
            assert contamination == "auto"
        def fit(self, features):
            self.features = [list(row) for row in features]
            if fitted is not None:
                fitted.append(self.features)
            return self
        def score_samples(self, features):
            return Scores(-float(row[1]) for row in features)

    sklearn = types.ModuleType("sklearn")
    ensemble = types.ModuleType("sklearn.ensemble")
    ensemble.IsolationForest = FakeIsolationForest
    sklearn.ensemble = ensemble
    monkeypatch.setitem(sys.modules, "sklearn", sklearn)
    monkeypatch.setitem(sys.modules, "sklearn.ensemble", ensemble)


def series(values):
    start = date(2026, 1, 1)
    return [{"Provider": "AWS", "ServiceName": "EC2", "BillingCurrency": "USD",
             "Date": start + timedelta(days=i), "ObservedCost": value,
             "ChargeCategory": "Usage"} for i, value in enumerate(values)]


def test_point_in_time_training_excludes_current_and_future(monkeypatch):
    snapshots = []
    fake_sklearn(monkeypatch, snapshots)
    values = [10.0] * 6 + [500.0, 10.0, 10000.0]
    rows = series(values)
    anomalies, statuses = score_isolation_forest(rows,
        StatisticalConfig(min_history=3, threshold=3, min_absolute_impact=1,
                          min_percentage_impact=10))
    # Day index 6 trains only on usable features from earlier dates; day zero
    # has no prior-relative-change feature and is deliberately omitted.
    assert len(snapshots[2]) == 5
    assert len(statuses) == len(rows)
    assert [item["HistoryCount"] for item in statuses] == list(range(len(rows)))
    assert statuses[6]["Status"] == "anomaly"
    assert anomalies and anomalies[0]["ObservedCost"] == 500.0

    # Changing only future values leaves the model training data for day index 6 unchanged.
    second_snapshots = []
    fake_sklearn(monkeypatch, second_snapshots)
    altered = rows[:7] + [{**rows[7], "ObservedCost": 70000.0}, rows[8]]
    score_isolation_forest(altered, StatisticalConfig(min_history=3, threshold=3,
        min_absolute_impact=1, min_percentage_impact=10))
    assert snapshots[3] == second_snapshots[3]


def test_insufficient_and_sufficient_history_statuses_are_explicit(monkeypatch):
    fake_sklearn(monkeypatch)
    config = StatisticalConfig(min_history=3)
    short_found, short_statuses = score_isolation_forest(series([10, 11]), config)
    assert short_found == []
    assert [status["HistoryCount"] for status in short_statuses] == [0, 1]
    assert all(status["Status"] == "insufficient_history" for status in short_statuses)

    found, statuses = score_isolation_forest(series([10] * 5 + [100]), config)
    assert len(statuses) == 6
    assert [status["HistoryCount"] for status in statuses] == list(range(6))
    assert [status["Status"] for status in statuses[:4]] == ["insufficient_history"] * 4
    assert statuses[4]["TrainingCount"] == 3
    assert statuses[4]["Status"] in {"normal", "anomaly"}
    assert statuses[-1]["Status"] in {"normal", "anomaly"}


def test_real_sklearn_runtime_is_deterministic_when_installed():
    if importlib.util.find_spec("sklearn") is None:
        pytest.skip("scikit-learn is declared but not installed in this environment")
    values = [10.0] * 20 + [500.0]
    rows = series(values)
    config = StatisticalConfig(min_history=5, min_absolute_impact=1,
                               min_percentage_impact=10)
    first, _ = score_isolation_forest(rows, config)
    second, _ = score_isolation_forest(rows, config)
    assert first == second
