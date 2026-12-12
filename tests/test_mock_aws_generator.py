"""Unit tests for the synthetic AWS CUR mock generator."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import unittest

import pyarrow.parquet as pq

from src.ingestion_focus.mock_aws_generator import (
    AWS_CUR_COLUMNS,
    SUPPORTED_AWS_SERVICES,
    generate_aws_billing_records,
    generate_aws_cur_parquet,
    main as aws_cli_main,
    validate_aws_columns,
    validate_aws_record,
    validate_aws_records,
)


class MockAwsGeneratorTests(unittest.TestCase):
    def test_row_counts_and_zero_rows(self) -> None:
        records = generate_aws_billing_records(rows=150, seed=7)
        self.assertEqual(len(records), 150)

        empty_records = generate_aws_billing_records(rows=0, seed=7)
        self.assertEqual(empty_records, [])

    def test_invalid_generation_params_raise(self) -> None:
        with self.assertRaises(ValueError):
            generate_aws_billing_records(rows=-1)
        with self.assertRaises(ValueError):
            generate_aws_billing_records(rows=10, days=0)

    def test_required_source_columns_and_services(self) -> None:
        records = generate_aws_billing_records(rows=250, seed=42)
        self.assertEqual(validate_aws_columns(records[0].keys()), [])
        self.assertIn("lineItem/UnblendedCost", records[0])
        self.assertIn("lineItem/UsageAmount", records[0])

        services_seen = {row["product/ProductName"] for row in records}
        self.assertEqual(services_seen, set(SUPPORTED_AWS_SERVICES))
        for row in records:
            self.assertEqual(row["bill/BillingEntity"], "AWS")
            self.assertEqual(row["lineItem/CurrencyCode"], "USD")
            self.assertTrue(row["resourceTags/user:BusinessUnit"])

    def test_valid_costs_and_dates(self) -> None:
        records = generate_aws_billing_records(rows=100, seed=99)
        validate_aws_records(records)

        for row in records:
            self.assertGreater(row["lineItem/UsageAmount"], 0)
            self.assertGreaterEqual(row["lineItem/UnblendedCost"], 0)
            self.assertGreaterEqual(row["lineItem/NetAmortizedCost"], 0)
            self.assertLessEqual(
                row["lineItem/NetAmortizedCost"], row["lineItem/UnblendedCost"]
            )
            start = row["lineItem/UsageStartDate"]
            end = row["lineItem/UsageEndDate"]
            self.assertIsInstance(start, datetime)
            self.assertIsInstance(end, datetime)
            self.assertEqual(start.tzinfo, timezone.utc)
            self.assertEqual(end - start, timedelta(hours=1))

    def test_reproducibility_with_identical_seeds(self) -> None:
        first = generate_aws_billing_records(rows=75, seed=1234)
        second = generate_aws_billing_records(rows=75, seed=1234)
        different = generate_aws_billing_records(rows=75, seed=5678)

        self.assertEqual(first, second)
        self.assertNotEqual(first, different)

    def test_validator_rejects_invalid_records(self) -> None:
        valid = generate_aws_billing_records(rows=1, seed=42)[0]
        bad = dict(valid)
        bad["bill/BillingEntity"] = "GCP"
        bad["lineItem/UnblendedCost"] = -1.5
        bad["lineItem/NetAmortizedCost"] = 10.0
        bad["lineItem/UsageEndDate"] = valid["lineItem/UsageStartDate"]
        bad["product/ProductName"] = "UnknownService"

        errors = validate_aws_record(bad)
        self.assertGreaterEqual(len(errors), 4)

    def test_parquet_export_and_reload_and_cli(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            output_file = Path(tmp_dir) / "aws_cur_test.parquet"
            records, written_path = generate_aws_cur_parquet(
                rows=60,
                seed=2026,
                output_path=output_file,
            )
            self.assertEqual(written_path, output_file)
            self.assertTrue(output_file.exists())

            table = pq.read_table(output_file)
            self.assertEqual(table.num_rows, 60)
            self.assertEqual(tuple(table.column_names), AWS_CUR_COLUMNS)
            reloaded = table.to_pylist()
            self.assertEqual(reloaded, records)

            cli_output = Path(tmp_dir) / "aws_cli.parquet"
            exit_code = aws_cli_main(
                ["--rows", "25", "--seed", "11", "--output", str(cli_output)]
            )
            self.assertEqual(exit_code, 0)
            self.assertEqual(pq.read_table(cli_output).num_rows, 25)


if __name__ == "__main__":
    unittest.main()
