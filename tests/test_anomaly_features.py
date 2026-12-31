from datetime import date, datetime, timezone

from src.anomaly.features import add_change_features, prepare_daily_series


def row(day, cost=10, **extra):
    return {"Provider": "AWS", "ServiceName": "EC2", "BillingCurrency": "USD",
            "ChargePeriodStart": day, "EffectiveCost": cost, "ChargeCategory": "Usage", **extra}


def test_utc_daily_aggregation_grouping_and_safe_changes():
    rows = [row(datetime(2026, 1, 1, 23, tzinfo=timezone.utc), 5),
            row(datetime(2026, 1, 1, 2, tzinfo=timezone.utc), 7)]
    daily, excluded, count = prepare_daily_series(rows)
    assert count == 2 and excluded["missing_cost"] == 0
    assert daily[0]["Date"] == date(2026, 1, 1)
    assert daily[0]["ObservedCost"] == 12
    changed = add_change_features(daily)
    assert changed[0]["PercentageChange"] is None


def test_invalid_rows_counted_and_account_region_separate():
    daily, excluded, count = prepare_daily_series([
        row("bad", 1), row(date(2026, 1, 1), None), row(date(2026, 1, 1), 3),
        row(date(2026, 1, 2), 3, SubAccountId="a", RegionId="east")
    ], group_by=("account", "region"))
    assert count == 4 and len(daily) == 1
    assert excluded["missing_charge_period_start"] == 1
    assert excluded["missing_cost"] == 1
    assert excluded["missing_group_identifier"] == 1
    assert daily[0]["SubAccountId"] == "a" and daily[0]["RegionId"] == "east"


def test_distinct_currencies_remain_distinct():
    rows = [row(date(2026, 1, 1), 3), {**row(date(2026, 1, 1), 8), "BillingCurrency": "EUR"}]
    daily, _, _ = prepare_daily_series(rows)
    assert len(daily) == 2
    assert {r["BillingCurrency"] for r in daily} == {"USD", "EUR"}


def test_credit_and_adjustment_exclusions_are_counted_separately():
    daily, excluded, count = prepare_daily_series([
        row(date(2026, 1, 1), 10),
        row(date(2026, 1, 1), -2, ChargeCategory="Credit"),
        row(date(2026, 1, 2), -3, ChargeCategory="Adjustment"),
    ])
    assert count == 3
    assert sum(item["RecordCount"] for item in daily) == 1
    assert excluded["credit_records"] == 1
    assert excluded["adjustment_records"] == 1


def test_add_change_features_computes_day_over_day_and_handles_zero_prior():
    daily, _, _ = prepare_daily_series([
        row(date(2026, 1, 1), 0.0),
        row(date(2026, 1, 2), 25.0),
        row(date(2026, 1, 3), 50.0),
    ])
    changed = add_change_features(daily)
    assert [item["AbsoluteChange"] for item in changed] == [None, 25.0, 25.0]
    assert changed[0]["PercentageChange"] is None
    assert changed[1]["PercentageChange"] is None
    assert changed[2]["PercentageChange"] == 100.0
