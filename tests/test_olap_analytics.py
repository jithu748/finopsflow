"""Tests for DuckDB analytics using isolated temporary Parquet datasets."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import unittest

import pyarrow as pa
import pyarrow.parquet as pq

from src.focus_etl.normalization_utils import FOCUS_1_0_ARROW_SCHEMA, FOCUS_1_0_COLUMNS
from src.olap.analytics import DuckDBAnalytics, create_analytics_view, open_connection


def _row(
    provider: str = "AWS",
    service: str = "Amazon EC2",
    start: datetime | None = None,
    billed: float | None = 10.0,
    effective: float | None = 8.0,
    currency: str = "USD",
) -> dict:
    row = {column: None for column in FOCUS_1_0_COLUMNS}
    row.update(
        {
            "BilledCost": billed,
            "BillingAccountId": "account-1",
            "BillingCurrency": currency,
            "ChargeCategory": "Usage",
            "ChargeDescription": "test charge",
            "ChargePeriodStart": start or datetime(2026, 12, 1, tzinfo=timezone.utc),
            "ChargePeriodEnd": (start or datetime(2026, 12, 1, tzinfo=timezone.utc))
            + timedelta(hours=1),
            "EffectiveCost": effective,
            "InvoiceIssuer": provider,
            "Provider": provider,
            "Publisher": provider,
            "ServiceCategory": "Compute",
            "ServiceName": service,
        }
    )
    return row


class DuckDBAnalyticsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.parquet_path = self.root / "focus.parquet"

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def write_dataset(self, rows: list[dict]) -> None:
        table = pa.Table.from_pylist(rows, schema=FOCUS_1_0_ARROW_SCHEMA)
        pq.write_table(table, self.parquet_path)

    def test_connection_and_view_load(self) -> None:
        connection = open_connection()
        try:
            self.write_dataset([_row()])
            create_analytics_view(connection, self.parquet_path)
            self.assertEqual(
                connection.execute("SELECT current_setting('TimeZone')").fetchone()[0],
                "UTC",
            )
            self.assertEqual(
                connection.execute("SELECT count(*) FROM normalized_costs").fetchone()[0],
                1,
            )
            description = connection.execute("DESCRIBE normalized_costs").fetchall()
            columns = [row[0] for row in description]
            self.assertEqual(tuple(columns), FOCUS_1_0_COLUMNS)
            duck_types = {row[0]: row[1] for row in description}
            self.assertEqual(duck_types["Provider"], "VARCHAR")
            self.assertEqual(duck_types["BilledCost"], "DOUBLE")
            self.assertIn("TIMESTAMP", duck_types["ChargePeriodStart"])
        finally:
            connection.close()

    def test_provider_service_and_cost_aggregations(self) -> None:
        self.write_dataset(
            [
                _row("AWS", "Amazon EC2", billed=10, effective=8),
                _row("AWS", "Amazon EC2", billed=5, effective=4),
                _row("Azure", "Virtual Machines", billed=20, effective=18, currency="EUR"),
            ]
        )
        with DuckDBAnalytics(self.parquet_path) as analytics:
            billed = analytics.billed_by_provider()
            self.assertEqual(
                [(r["provider"], r["billed_cost"]) for r in billed],
                [("AWS", 15), ("Azure", 20)],
            )
            effective = analytics.effective_by_provider()
            self.assertEqual(
                [(r["provider"], r["effective_cost"]) for r in effective],
                [("AWS", 12), ("Azure", 18)],
            )
            services = analytics.cost_by_service()
            self.assertEqual(services[0]["service_name"], "Virtual Machines")
            self.assertEqual(services[0]["billed_cost"], 20)
            self.assertEqual(analytics.provider_service_breakdown()[0]["provider"], "AWS")
            comparison = analytics.billed_vs_effective()
            self.assertEqual(comparison[0]["billed_minus_effective"], 3)
            self.assertEqual(len(analytics.currency_summary()), 2)

    def test_daily_and_monthly_aggregation_use_charge_period_start(self) -> None:
        self.write_dataset(
            [
                # These instants fall on the previous date in US time zones.
                _row(start=datetime(2026, 12, 1, 0, 15, tzinfo=timezone.utc), billed=2, effective=1),
                # This instant falls in January in UTC+14 but remains December in UTC.
                _row(start=datetime(2026, 12, 31, 23, 45, tzinfo=timezone.utc), billed=3, effective=2),
                _row(start=datetime(2027, 1, 1, 0, 15, tzinfo=timezone.utc), billed=4, effective=3),
            ]
        )
        with DuckDBAnalytics(self.parquet_path) as analytics:
            self.assertEqual(
                analytics.connection.execute("SELECT current_setting('TimeZone')").fetchone()[0],
                "UTC",
            )
            daily = analytics.daily_spending()
            self.assertEqual([row["usage_date"] for row in daily], [
                datetime(2026, 12, 1).date(),
                datetime(2026, 12, 31).date(),
                datetime(2027, 1, 1).date(),
            ])
            self.assertEqual([row["billed_cost"] for row in daily], [2, 3, 4])
            monthly = analytics.monthly_spending()
            self.assertEqual([row["usage_month"] for row in monthly], [
                datetime(2026, 12, 1).date(),
                datetime(2027, 1, 1).date(),
            ])
            self.assertEqual([row["billed_cost"] for row in monthly], [5, 4])
            self.assertEqual([row["effective_cost"] for row in monthly], [3, 3])

    def test_view_configuration_resets_existing_connection_timezone(self) -> None:
        self.write_dataset([_row()])
        connection = open_connection()
        try:
            connection.execute("SET TimeZone = 'Pacific/Auckland'")
            create_analytics_view(connection, self.parquet_path)
            self.assertEqual(
                connection.execute("SELECT current_setting('TimeZone')").fetchone()[0],
                "UTC",
            )
        finally:
            connection.close()

    def test_top_ten_and_data_quality_null_counts(self) -> None:
        rows = [
            _row(
                service=f"Service {i}",
                billed=None if i == 0 else 1,
                effective=None if i == 0 else float(i),
            )
            for i in range(12)
        ]
        rows[1]["ServiceName"] = None
        rows[2]["Provider"] = None
        nullable_quality_columns = {"BilledCost", "EffectiveCost", "Provider", "ServiceName"}
        quality_fixture_schema = pa.schema(
            [
                pa.field(
                    field.name,
                    field.type,
                    nullable=True if field.name in nullable_quality_columns else field.nullable,
                    metadata=field.metadata,
                )
                for field in FOCUS_1_0_ARROW_SCHEMA
            ],
            metadata=FOCUS_1_0_ARROW_SCHEMA.metadata,
        )
        table = pa.Table.from_pylist(rows, schema=quality_fixture_schema)
        pq.write_table(table, self.parquet_path)
        with DuckDBAnalytics(self.parquet_path) as analytics:
            self.assertEqual(len(analytics.top_10_services()), 10)
            quality = analytics.data_quality_summary()
            self.assertEqual(quality["record_count"], 12)
            self.assertEqual(quality["null_provider_count"], 1)
            self.assertEqual(quality["null_service_count"], 1)
            self.assertEqual(quality["null_billed_cost_count"], 1)
            self.assertEqual(quality["null_effective_cost_count"], 1)
            self.assertEqual(quality["billing_period_start_populated_count"], 0)

    def test_empty_dataset_returns_empty_reports_and_zero_quality_counts(self) -> None:
        self.write_dataset([])
        with DuckDBAnalytics(self.parquet_path) as analytics:
            output = analytics.all_analytics()
            for key, rows in output.items():
                if key != "data_quality":
                    self.assertEqual(rows, [], key)
            self.assertEqual(output["data_quality"]["record_count"], 0)
            self.assertEqual(output["data_quality"]["null_provider_count"], 0)

    def test_missing_path_and_incomplete_schema_errors(self) -> None:
        with self.assertRaises(FileNotFoundError):
            DuckDBAnalytics(self.root / "missing.parquet")
        pq.write_table(pa.table({"Provider": ["AWS"]}), self.parquet_path)
        with self.assertRaisesRegex(ValueError, "missing required FOCUS"):
            DuckDBAnalytics(self.parquet_path)


if __name__ == "__main__":
    unittest.main()
