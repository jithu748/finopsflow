"""Unit tests for the synthetic Azure billing mock generator."""

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import tempfile
import unittest

import pyarrow.parquet as pq

from src.ingestion_focus.mock_azure_generator import (
    AZURE_BILLING_COLUMNS,
    SUPPORTED_AZURE_METER_CATEGORIES,
    generate_azure_billing_parquet,
    generate_azure_billing_records,
    main as azure_cli_main,
    validate_azure_columns,
    validate_azure_record,
    validate_azure_records,
)


class MockAzureGeneratorTests(unittest.TestCase):
    def test_row_counts_and_zero_rows(self) -> None:
        records = generate_azure_billing_records(rows=150, seed=7)
        self.assertEqual(len(records), 150)

        empty_records = generate_azure_billing_records(rows=0, seed=7)
        self.assertEqual(empty_records, [])

    def test_invalid_generation_params_raise(self) -> None:
        with self.assertRaises(ValueError):
            generate_azure_billing_records(rows=-5)
        with self.assertRaises(ValueError):
            generate_azure_billing_records(rows=10, days=0)

    def test_required_source_columns_and_services(self) -> None:
        records = generate_azure_billing_records(rows=250, seed=42)
        self.assertEqual(validate_azure_columns(records[0].keys()), [])
        self.assertIn("CostInBillingCurrency", records[0])
        self.assertIn("Quantity", records[0])

        services_seen = {row["MeterCategory"] for row in records}
        self.assertEqual(services_seen, set(SUPPORTED_AZURE_METER_CATEGORIES))
        for row in records:
            self.assertEqual(row["PublisherType"], "Azure")
            self.assertEqual(row["BillingCurrency"], "USD")
            parsed_tags = json.loads(row["Tags"])
            self.assertIn("BusinessUnit", parsed_tags)
            self.assertTrue(parsed_tags["BusinessUnit"])

    def test_valid_costs_and_dates(self) -> None:
        records = generate_azure_billing_records(rows=100, seed=99)
        validate_azure_records(records)

        for row in records:
            self.assertGreater(row["Quantity"], 0)
            self.assertGreaterEqual(row["CostInBillingCurrency"], 0)
            self.assertGreaterEqual(row["AmortizedCost"], 0)
            self.assertLessEqual(row["AmortizedCost"], row["CostInBillingCurrency"])
            start = row["ServicePeriodStartDate"]
            end = row["ServicePeriodEndDate"]
            self.assertIsInstance(start, datetime)
            self.assertIsInstance(end, datetime)
            self.assertEqual(start.tzinfo, timezone.utc)
            self.assertEqual(end - start, timedelta(hours=1))

    def test_reproducibility_with_identical_seeds(self) -> None:
        first = generate_azure_billing_records(rows=75, seed=1234)
        second = generate_azure_billing_records(rows=75, seed=1234)
        different = generate_azure_billing_records(rows=75, seed=5678)

        self.assertEqual(first, second)
        self.assertNotEqual(first, different)

    def test_validator_rejects_invalid_records(self) -> None:
        valid = generate_azure_billing_records(rows=1, seed=42)[0]
        bad = dict(valid)
        bad["PublisherType"] = "AWS"
        bad["CostInBillingCurrency"] = -2.0
        bad["AmortizedCost"] = 5.0
        bad["ServicePeriodEndDate"] = valid["ServicePeriodStartDate"]
        bad["MeterCategory"] = "UnknownService"
        bad["Tags"] = "{not-valid-json"

        errors = validate_azure_record(bad)
        self.assertGreaterEqual(len(errors), 5)

    def test_parquet_export_and_reload_and_cli(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            output_file = Path(tmp_dir) / "azure_billing_test.parquet"
            records, written_path = generate_azure_billing_parquet(
                rows=60,
                seed=2026,
                output_path=output_file,
            )
            self.assertEqual(written_path, output_file)
            self.assertTrue(output_file.exists())

            table = pq.read_table(output_file)
            self.assertEqual(table.num_rows, 60)
            self.assertEqual(tuple(table.column_names), AZURE_BILLING_COLUMNS)
            reloaded = table.to_pylist()
            self.assertEqual(reloaded, records)

            cli_output = Path(tmp_dir) / "azure_cli.parquet"
            exit_code = azure_cli_main(
                ["--rows", "25", "--seed", "11", "--output", str(cli_output)]
            )
            self.assertEqual(exit_code, 0)
            self.assertEqual(pq.read_table(cli_output).num_rows, 25)


if __name__ == "__main__":
    unittest.main()
