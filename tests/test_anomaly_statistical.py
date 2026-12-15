from datetime import date, timedelta

from src.anomaly.statistical import StatisticalConfig, score_statistical


def series(values, provider="AWS", service="EC2", currency="USD", charge="Usage"):
    start = date(2026, 1, 1)
    return [{"Provider": provider, "ServiceName": service, "BillingCurrency": currency,
             "Date": start + timedelta(days=i), "ObservedCost": value, "ChargeCategory": charge}
            for i, value in enumerate(values)]


def test_stable_series_and_gradual_increase():
    config = StatisticalConfig(min_history=5, threshold=3, min_absolute_impact=2, min_percentage_impact=25)
    stable, _ = score_statistical(series([10] * 12), config)
    gradual, _ = score_statistical(series([10, 11, 12, 13, 14, 15, 16, 17, 18, 19]), config)
    assert stable == []
    assert len(gradual) < 4


def test_known_spike_and_prior_only_baseline():
    rows = series([10] * 8 + [100, 10])
    found, statuses = score_statistical(rows, StatisticalConfig(min_history=5, threshold=3,
                                  min_absolute_impact=5, min_percentage_impact=50))
    assert found[0]["Date"] == rows[8]["Date"]
    assert found[0]["ExpectedCost"] == 10
    assert found[0]["AbsoluteDelta"] == 90
    assert statuses[0]["Status"] == "insufficient_history"


def test_future_observations_do_not_change_mad_or_iqr_score():
    config = StatisticalConfig(min_history=5, threshold=2, min_absolute_impact=1,
                               min_percentage_impact=10)
    prefix = series([10, 11, 10, 9, 10, 40, 10])
    future_changed = prefix[:6] + [{**prefix[6], "ObservedCost": 10000}]
    for method in ("mad", "iqr"):
        first, _ = score_statistical(prefix, config, method)
        second, _ = score_statistical(future_changed, config, method)
        anomaly_date = prefix[5]["Date"]
        first_anomaly = next(item for item in first if item["Date"] == anomaly_date)
        second_anomaly = next(item for item in second if item["Date"] == anomaly_date)
        assert first_anomaly["ExpectedCost"] == second_anomaly["ExpectedCost"]
        assert first_anomaly["AnomalyScore"] == second_anomaly["AnomalyScore"]


def test_zero_baseline_and_minimum_impact_gates():
    config = StatisticalConfig(min_history=4, threshold=3, min_absolute_impact=1,
                               min_percentage_impact=50)
    found, _ = score_statistical(series([0] * 5 + [5]), config)
    assert len(found) == 1 and found[0]["ExpectedCost"] == 0
    assert found[0]["PercentageDelta"] is None


def test_currency_and_provider_service_cohorts_are_independent():
    rows = series([10] * 6 + [100]) + series([10] * 7, currency="EUR") + series([10] * 7, provider="Azure")
    found, _ = score_statistical(rows, StatisticalConfig(min_history=5, threshold=3,
                                  min_absolute_impact=5, min_percentage_impact=50))
    assert len(found) == 1 and found[0]["BillingCurrency"] == "USD"


def test_credits_are_scored_in_separate_charge_series():
    rows = series([10] * 7) + series([-100] * 7, charge="Credit")
    found, _ = score_statistical(rows, StatisticalConfig(min_history=3))
    assert not found


def test_iqr_detects_spike_and_obeys_threshold_and_impact_gates():
    values = series([10] * 8 + [100])
    base = StatisticalConfig(min_history=5, threshold=3, min_absolute_impact=1,
                             min_percentage_impact=25)
    found, _ = score_statistical(values, base, "iqr")
    assert len(found) == 1
    thresholded, _ = score_statistical(values, StatisticalConfig(**{**base.__dict__, "threshold": 1000}), "iqr")
    absolute_gated, _ = score_statistical(values, StatisticalConfig(**{**base.__dict__, "min_absolute_impact": 100}), "iqr")
    percent_gated, _ = score_statistical(values, StatisticalConfig(**{**base.__dict__, "min_percentage_impact": 1000}), "iqr")
    assert thresholded == [] and absolute_gated == [] and percent_gated == []


def test_iqr_zero_spread_uses_floor():
    found, _ = score_statistical(series([0] * 6 + [5]),
        StatisticalConfig(min_history=4, threshold=3, min_absolute_impact=1,
                          min_percentage_impact=50), "iqr")
    assert len(found) == 1 and found[0]["ExpectedCost"] == 0
