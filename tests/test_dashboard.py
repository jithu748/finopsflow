"""Focused tests for dashboard data access and filtering, without DuckDB execution."""

from datetime import date
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import types

from dashboard.data_access import (
    DBT_REQUIRED_COLUMNS,
    date_bounds,
    dimension_values,
    filter_rows,
    load_anomaly_report,
    load_dbt_marts,
    load_olap,
)


class DashboardDataAccessTests(unittest.TestCase):
    def test_filter_rows_applies_supported_dimensions_and_date_range(self) -> None:
        rows = [
            {"usage_date": "2026-12-01", "currency": "USD", "provider": "AWS", "business_unit": "CoreApp"},
            {"usage_date": "2026-12-02", "currency": "EUR", "provider": "Azure", "business_unit": "CoreApp"},
            {"usage_date": "2026-12-03", "currency": "USD", "provider": "AWS", "business_unit": "MLOps"},
        ]
        selected = filter_rows(
            rows,
            date_field="usage_date",
            start_date=date(2026, 12, 1),
            end_date=date(2026, 12, 2),
            currency="USD",
        )
        self.assertEqual(selected, [rows[0]])

    def test_filter_rows_ignores_dimensions_missing_from_contract(self) -> None:
        rows = [{"usage_date": "2026-12-01", "business_unit": "CoreApp"}]
        self.assertEqual(
            filter_rows(rows, provider="AWS", business_unit="CoreApp"), rows
        )

    def test_provider_filter_excludes_nonmatching_rows(self) -> None:
        rows = [
            {"Provider": "AWS", "currency": "USD"},
            {"Provider": "Azure", "currency": "USD"},
        ]
        self.assertEqual(filter_rows(rows, provider="AWS"), [rows[0]])

    def test_business_unit_filter_excludes_nonmatching_rows(self) -> None:
        rows = [
            {"business_unit": "CoreApp", "billing_currency": "USD"},
            {"business_unit": "MLOps", "billing_currency": "USD"},
        ]
        self.assertEqual(filter_rows(rows, business_unit="CoreApp"), [rows[0]])

    def test_date_filter_retains_rows_with_unassignable_dates(self) -> None:
        rows = [{"usage_date": None, "primary_status": "excluded"}, {"usage_date": "2026-12-01"}]
        filtered = filter_rows(rows, date_field="usage_date", start_date=date(2026, 12, 1), end_date=date(2026, 12, 1))
        self.assertEqual(filtered, rows)

    def test_dimension_values_and_date_bounds_ignore_null_or_invalid_values(self) -> None:
        rows = [
            {"Provider": "Azure", "Date": "2026-12-02T08:00:00Z"},
            {"provider": "AWS", "Date": "bad-date"},
            {"Provider": None, "Date": None},
        ]
        self.assertEqual(dimension_values(rows, fields=("provider", "Provider")), ["AWS", "Azure"])
        self.assertEqual(date_bounds(rows, fields=("Date",)), (date(2026, 12, 2), date(2026, 12, 2)))

    def test_load_anomaly_report_accepts_documented_shape_and_rejects_malformed_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "report.json"
            path.write_text(json.dumps({
                "run_metadata": {"detection_method": "mad", "config": {"threshold": 3.5}},
                "anomalies": [],
            }), encoding="utf-8")
            self.assertEqual(load_anomaly_report(path)["run_metadata"]["detection_method"], "mad")
            path.write_text("{broken", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Could not read anomaly JSON"):
                load_anomaly_report(path)
            path.write_text(json.dumps({"run_metadata": [], "anomalies": []}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "run_metadata"):
                load_anomaly_report(path)

    def test_load_anomaly_report_rejects_malformed_status_entries(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "report.json"
            for malformed in (None, "not-a-status", 7):
                path.write_text(json.dumps({"statuses": [malformed], "anomalies": []}), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "statuses.*JSON objects"):
                    load_anomaly_report(path)

    def test_filter_rows_skips_malformed_entries_with_and_without_date_filters(self) -> None:
        rows = [None, "not-a-row", 7, {"Date": "2026-12-01", "Status": "normal"}]
        self.assertEqual(filter_rows(rows), [rows[-1]])
        self.assertEqual(
            filter_rows(
                rows,
                date_field="Date",
                start_date=date(2026, 12, 1),
                end_date=date(2026, 12, 2),
            ),
            [rows[-1]],
        )

    def test_loaders_give_actionable_missing_input_errors(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "missing.parquet"
            with self.assertRaisesRegex(FileNotFoundError, "normalizer"):
                load_olap(missing)
            with self.assertRaisesRegex(FileNotFoundError, "dbt build"):
                load_dbt_marts(missing)

    def test_dbt_mart_reader_opens_database_read_only_and_uses_existing_columns(self) -> None:
        class Cursor:
            description = [("match_status",)]

            def __init__(self, rows):
                self.rows = rows

            def fetchall(self):
                return self.rows

        class Connection:
            closed = False

            def execute(self, sql):
                if sql == "SHOW TABLES":
                    return Cursor([("daily_unit_economics",), ("daily_cost_data_quality",)])
                if sql.startswith("DESCRIBE"):
                    table = "daily_unit_economics" if "daily_unit_economics" in sql else "daily_cost_data_quality"
                    return Cursor([(column,) for column in DBT_REQUIRED_COLUMNS[table]])
                return Cursor([("matched",)])

            def close(self):
                self.closed = True

        connection = Connection()
        calls = []
        fake_duckdb = types.SimpleNamespace(connect=lambda *args, **kwargs: (calls.append((args, kwargs)) or connection))
        with tempfile.TemporaryDirectory() as tmp:
            database = Path(tmp) / "units.duckdb"
            database.touch()
            with patch.dict("sys.modules", {"duckdb": fake_duckdb}):
                marts = load_dbt_marts(database)
        self.assertIs(calls[0][1]["read_only"], True)
        self.assertTrue(connection.closed)
        self.assertEqual(marts["unit_economics"], [{"match_status": "matched"}])

    def test_olap_loader_calls_only_dashboard_required_reports(self) -> None:
        class FakeAnalytics:
            def __init__(self, path):
                self.called = []

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, traceback):
                return None

            def all_analytics(self):
                raise AssertionError("Dashboard must not call every OLAP report")

        for report in ("daily_spending", "monthly_spending", "effective_by_provider", "provider_service_breakdown", "cost_by_service"):
            def method(self, report=report):
                self.called.append(report)
                return [{"source_report": report}]
            setattr(FakeAnalytics, report, method)

        fake_module = types.ModuleType("src.olap.analytics")
        fake_module.DuckDBAnalytics = FakeAnalytics
        with tempfile.TemporaryDirectory() as tmp:
            parquet = Path(tmp) / "focus.parquet"
            parquet.touch()
            with patch.dict("sys.modules", {"src.olap.analytics": fake_module}):
                reports = load_olap(parquet)

        self.assertEqual(set(reports), {"daily_spending", "monthly_spending", "effective_by_provider", "provider_service_breakdown", "cost_by_service"})


if __name__ == "__main__":
    unittest.main()
