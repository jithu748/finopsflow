from datetime import date, timedelta
import json
import sys
import types

from src.anomaly.detector import AnomalyConfig, detect_records
from src.anomaly.reporting import write_report


def records(values):
    return [{"Provider": "AWS", "ServiceName": "EC2", "BillingCurrency": "USD",
             "ChargePeriodStart": date(2026, 1, 1) + timedelta(days=i), "EffectiveCost": value,
             "ChargeCategory": "Usage"} for i, value in enumerate(values)]


def test_pipeline_reports_spike_counts_and_json_safe_dates():
    report = detect_records(records([10] * 7 + [100]),
        config=AnomalyConfig(min_history=5, threshold=3, min_absolute_impact=2, min_percentage_impact=50))
    assert report["anomaly_counts"]["total"] == 1
    assert report["anomaly_counts"]["by_provider"] == {"AWS": 1}
    assert report["record_counts"]["input_records"] == 8
    assert report["record_counts"]["processed_records"] == 8
    assert report["observation_counts"]["scored_daily_observations"] == 3
    assert report["observation_counts"]["insufficient_history_daily_observations"] == 5
    encoded = write_report(report)
    assert json.loads(encoded)["anomalies"][0]["Date"] == "2026-01-08"


def test_missing_fields_empty_input_and_invalid_status():
    report = detect_records([
        {"Provider": "AWS", "ServiceName": "EC2", "BillingCurrency": "USD",
         "ChargePeriodStart": None, "EffectiveCost": 2},
        {"Provider": "AWS", "ServiceName": "EC2", "BillingCurrency": "USD",
         "EffectiveCost": 3},
    ],
                            config=AnomalyConfig(min_history=2))
    assert report["status"] == "invalid_data"
    assert report["excluded_records"]["missing_charge_period_start"] == 2
    empty = detect_records([])
    assert empty["record_counts"] == {"input_records": 0, "processed_records": 0,
                                      "excluded_records": 0}
    assert empty["observation_counts"] == {"scored_daily_observations": 0,
        "insufficient_history_daily_observations": 0}
    assert empty["anomalies"] == []


def test_missing_cost_is_excluded():
    report = detect_records([{"Provider": "AWS", "ServiceName": "EC2", "BillingCurrency": "USD",
                              "ChargePeriodStart": date(2026, 1, 1), "EffectiveCost": None}])
    assert report["excluded_records"]["missing_cost"] == 1


def test_missing_charge_period_start_is_not_replaced_by_other_date_field():
    report = detect_records([{"Provider": "AWS", "ServiceName": "EC2", "BillingCurrency": "USD",
        "ChargePeriodStart": None, "Date": date(2026, 1, 1), "EffectiveCost": 100,
        "ChargeCategory": "Credit"}],
        config=AnomalyConfig(min_history=2))
    assert report["record_counts"] == {"input_records": 1, "processed_records": 0,
                                       "excluded_records": 1}
    assert report["excluded_records"]["missing_charge_period_start"] == 1
    assert report["charge_category_exclusions"]["credit_records"] == 1
    assert report["anomalies"] == []
    assert report["statuses"] == []


def test_range_accounting_for_missing_timestamp_warmup_and_outside_dates(monkeypatch):
    from src.anomaly.detector import AnomalyConfig, AnomalyDetector

    first = date(2026, 2, 1)
    source_rows = [
        {"Provider": "AWS", "ServiceName": "EC2", "BillingCurrency": "USD", "Date": first,
         "ChargeCategory": "Usage", "InputRecordCount": 1, "CostRecordCount": 1, "Cost": 10.0},
        {"Provider": "AWS", "ServiceName": "EC2", "BillingCurrency": "USD", "Date": first + timedelta(days=1),
         "ChargeCategory": "Usage", "InputRecordCount": 1, "CostRecordCount": 1, "Cost": 11.0},
        {"Provider": "AWS", "ServiceName": "EC2", "BillingCurrency": "USD", "Date": first + timedelta(days=3),
         "ChargeCategory": "Usage", "InputRecordCount": 1, "CostRecordCount": 1, "Cost": 13.0},
        {"Provider": "AWS", "ServiceName": "EC2", "BillingCurrency": "USD", "Date": None,
         "ChargeCategory": "Usage", "InputRecordCount": 1, "CostRecordCount": 1, "Cost": 99.0},
    ]

    class FakeAnalytics:
        def __init__(self, path): pass
        def __enter__(self): return self
        def __exit__(self, *args): return None
        def query(self, sql): return source_rows

    package = types.ModuleType("src.olap")
    package.__path__ = []
    module = types.ModuleType("src.olap.analytics")
    module.DuckDBAnalytics = FakeAnalytics
    monkeypatch.setitem(sys.modules, "src.olap", package)
    monkeypatch.setitem(sys.modules, "src.olap.analytics", module)

    scenarios = [
        (None, None, 4, 0, 0),
        (first + timedelta(days=1), None, 3, 1, 0),
        (None, first + timedelta(days=1), 3, 0, 1),
        (first + timedelta(days=1), first + timedelta(days=1), 2, 1, 1),
    ]
    for start_date, end_date, expected_input, expected_warmup, expected_outside in scenarios:
        report = AnomalyDetector(config=AnomalyConfig(min_history=5)).run(
            start_date=start_date, end_date=end_date)
        counts = report["record_counts"]
        assert counts["input_records"] == expected_input
        assert counts["processed_records"] + counts["excluded_records"] == expected_input
        assert counts["excluded_records"] == 1
        assert report["excluded_records"]["missing_charge_period_start"] == 1
        assert report["run_metadata"]["warmup_input_records"] == expected_warmup
        assert report["run_metadata"]["outside_date_range_records"] == expected_outside
        assert report["run_metadata"]["source_records_read"] == 4
        assert report["run_metadata"]["missing_charge_period_start_records"] == 1
        assert all(item["Date"] is not None for item in report["statuses"])
        if start_date is not None:
            assert all(item["Date"] >= start_date for item in report["statuses"])
        if end_date is not None:
            assert all(item["Date"] <= end_date for item in report["statuses"])


def test_credits_and_adjustments_are_reported_but_not_scored():
    rows = records([10] * 8)
    rows += [{**records([-20])[0], "ChargeCategory": "Credit"},
             {**records([-30])[0], "ChargeCategory": "Adjustment"}]
    report = detect_records(rows, config=AnomalyConfig(min_history=5))
    assert report["excluded_records"]["credit_records"] == 1
    assert report["excluded_records"]["adjustment_records"] == 1
    assert report["record_counts"]["input_records"] == 10
    assert report["record_counts"]["processed_records"] == 8
    assert report["record_counts"]["excluded_records"] == 2
    assert report["status"] == "complete"


def test_date_range_uses_pre_start_warmup_and_limits_output(monkeypatch):
    from src.anomaly.detector import AnomalyConfig, AnomalyDetector

    start = date(2026, 1, 1)
    values = [10] * 7 + [100, 10, 10000]
    query_rows = [{"Provider": "AWS", "ServiceName": "EC2", "BillingCurrency": "USD",
        "Date": start + timedelta(days=i), "ChargeCategory": "Usage", "InputRecordCount": 1,
        "CostRecordCount": 1, "Cost": value} for i, value in enumerate(values)]

    class FakeAnalytics:
        def __init__(self, path):
            self.path = path
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return None
        def query(self, sql):
            return query_rows

    olap_package = types.ModuleType("src.olap")
    olap_package.__path__ = []
    analytics_module = types.ModuleType("src.olap.analytics")
    analytics_module.DuckDBAnalytics = FakeAnalytics
    monkeypatch.setitem(sys.modules, "src.olap", olap_package)
    monkeypatch.setitem(sys.modules, "src.olap.analytics", analytics_module)

    target_day = start + timedelta(days=7)
    report = AnomalyDetector("mock.parquet", AnomalyConfig(min_history=5, threshold=3,
        min_absolute_impact=2, min_percentage_impact=50)).run(
            method="mad", start_date=target_day, end_date=target_day)
    assert report["anomaly_counts"]["total"] == 1
    assert report["anomalies"][0]["Date"] == target_day
    assert report["anomalies"][0]["ExpectedCost"] == 10
    assert report["run_metadata"]["warmup_input_records"] == 7
    assert all(item["Date"] == target_day for item in report["statuses"])
    assert report["record_counts"]["input_records"] == 1


def test_date_range_empty_output_has_no_candidates_or_statuses(monkeypatch):
    from src.anomaly.detector import AnomalyConfig, AnomalyDetector
    class FakeAnalytics:
        def __init__(self, path): pass
        def __enter__(self): return self
        def __exit__(self, *args): return None
        def query(self, sql): return []
    package = types.ModuleType("src.olap")
    package.__path__ = []
    module = types.ModuleType("src.olap.analytics")
    module.DuckDBAnalytics = FakeAnalytics
    monkeypatch.setitem(sys.modules, "src.olap", package)
    monkeypatch.setitem(sys.modules, "src.olap.analytics", module)
    report = AnomalyDetector(config=AnomalyConfig()).run(
        start_date=date(2026, 1, 1), end_date=date(2026, 1, 3))
    assert report["anomalies"] == [] and report["statuses"] == []
    assert report["record_counts"]["input_records"] == 0


def test_cli_writes_combined_report_and_handles_missing_input(monkeypatch, tmp_path, capsys):
    from src.anomaly import detector as detector_module

    start = date(2026, 1, 1)
    values = [10.0] * 7 + [200.0]
    query_rows = [
        {
            "Provider": "AWS",
            "ServiceName": "Amazon EC2",
            "BillingCurrency": "USD",
            "Date": start + timedelta(days=i),
            "ChargeCategory": "Usage",
            "InputRecordCount": 1,
            "CostRecordCount": 1,
            "Cost": value,
        }
        for i, value in enumerate(values)
    ]

    class FakeAnalytics:
        def __init__(self, path):
            if str(path).endswith("missing.parquet"):
                raise FileNotFoundError(f"Normalized Parquet input not found: {path}")

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def query(self, sql):
            return query_rows

    olap_package = types.ModuleType("src.olap")
    olap_package.__path__ = []
    analytics_module = types.ModuleType("src.olap.analytics")
    analytics_module.DuckDBAnalytics = FakeAnalytics
    monkeypatch.setitem(sys.modules, "src.olap", olap_package)
    monkeypatch.setitem(sys.modules, "src.olap.analytics", analytics_module)

    out_path = tmp_path / "anomaly_report.json"
    exit_code = detector_module.main(
        ["--input", "mock.parquet", "--method", "all", "--min-history", "5", "--output", str(out_path)]
    )
    assert exit_code == 0
    saved = json.loads(out_path.read_text(encoding="utf-8"))
    assert saved["run_metadata"]["detection_method"] == "all"
    assert saved["run_metadata"]["mode"] == "report_only"
    assert {item["DetectionMethod"] for item in saved["anomalies"]} == {"mad", "iqr"}
    capsys.readouterr()

    missing_code = detector_module.main(["--input", "missing.parquet"])
    assert missing_code == 1
    error_payload = json.loads(capsys.readouterr().out)
    assert error_payload["status"] == "invalid_data"
    assert "missing.parquet" in error_payload["error"]
