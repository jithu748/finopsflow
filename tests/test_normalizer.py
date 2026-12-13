"""Integration and validation tests for the combined FOCUS 1.0 normalizer."""

from datetime import datetime, timezone
import json
from pathlib import Path
import tempfile
import unittest

import pyarrow.parquet as pq

from src.focus_etl.normalization_utils import (
    FOCUS_1_0_COLUMNS,
    validate_focus_normalized_columns,
    validate_focus_normalized_record,
)
from src.focus_etl.normalizer import (
    main as normalizer_cli_main,
    run_normalization_pipeline,
)
from src.ingestion_focus.mock_aws_generator import generate_aws_cur_parquet
from src.ingestion_focus.mock_azure_generator import generate_azure_billing_parquet


class NormalizerPipelineTests(unittest.TestCase):
    def test_end_to_end_combine_validate_and_reload_parquet(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            aws_path = root / "aws_raw.parquet"
            azure_path = root / "azure_raw.parquet"
            output_path = root / "focus_normalized.parquet"

            aws_rows, _ = generate_aws_cur_parquet(rows=80, seed=101, output_path=aws_path)
            azure_rows, _ = generate_azure_billing_parquet(
                rows=70, seed=202, output_path=azure_path
            )

            summary = run_normalization_pipeline(
                aws_input=aws_path,
                azure_input=azure_path,
                output_path=output_path,
            )

            self.assertEqual(summary.aws_rows, 80)
            self.assertEqual(summary.azure_rows, 70)
            self.assertEqual(summary.total_rows, 150)
            self.assertEqual(summary.providers, ("AWS", "Azure"))
            self.assertTrue(output_path.exists())

            table = pq.read_table(output_path)
            self.assertEqual(table.num_rows, 150)
            self.assertEqual(tuple(table.column_names), FOCUS_1_0_COLUMNS)
            self.assertEqual(validate_focus_normalized_columns(table.column_names), [])

            reloaded = table.to_pylist()
            providers = {row["Provider"] for row in reloaded}
            self.assertEqual(providers, {"AWS", "Azure"})

            expected_billed = sum(r["lineItem/UnblendedCost"] for r in aws_rows) + sum(
                r["CostInBillingCurrency"] for r in azure_rows
            )
            expected_effective = sum(r["lineItem/NetAmortizedCost"] for r in aws_rows) + sum(
                r["AmortizedCost"] for r in azure_rows
            )
            actual_billed = sum(row["BilledCost"] for row in reloaded)
            actual_effective = sum(row["EffectiveCost"] for row in reloaded)
            self.assertAlmostEqual(actual_billed, expected_billed, places=4)
            self.assertAlmostEqual(actual_effective, expected_effective, places=4)

            for row in reloaded:
                self.assertEqual(validate_focus_normalized_record(row), [])
                self.assertEqual(row["BillingCurrency"], "USD")
                self.assertLess(row["ChargePeriodStart"], row["ChargePeriodEnd"])
                self.assertIsNotNone(row["Tags"])
                parsed_tags = json.loads(row["Tags"])
                self.assertIn("BusinessUnit", parsed_tags)
                self.assertIsNone(row["ContractedCost"])
                self.assertIsNone(row["ListCost"])

    def test_validator_catches_invalid_values_and_allows_zero_or_credit(self) -> None:
        base = {col: None for col in FOCUS_1_0_COLUMNS}
        base.update(
            {
                "Provider": "AWS",
                "Publisher": "AWS",
                "InvoiceIssuer": "AWS",
                "BillingAccountId": "123456789012",
                "BillingCurrency": "USD",
                "ChargeCategory": "Usage",
                "ChargeDescription": "Free tier usage",
                "ChargeFrequency": "Usage-Based",
                "ChargePeriodStart": datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc),
                "ChargePeriodEnd": datetime(2026, 12, 1, 1, 0, tzinfo=timezone.utc),
                "PricingCategory": "Standard",
                "PricingQuantity": 1.0,
                "PricingUnit": "Hrs",
                "ServiceCategory": "Compute",
                "ServiceName": "Amazon EC2",
                "BilledCost": 0.0,
                "EffectiveCost": 0.0,
            }
        )
        self.assertEqual(validate_focus_normalized_record(base), [])

        credit = dict(base)
        credit["ChargeCategory"] = "Credit"
        credit["BilledCost"] = -5.0
        credit["EffectiveCost"] = -5.0
        self.assertEqual(validate_focus_normalized_record(credit), [])

        bad = dict(base)
        bad["Provider"] = "UnknownVendor"
        bad["BillingCurrency"] = "us"
        bad["BilledCost"] = -1.0
        bad["Tags"] = "[]"
        bad["ResourceId"] = "   "
        errors = validate_focus_normalized_record(bad)
        self.assertGreaterEqual(len(errors), 5)

    def test_cli_success_and_missing_file_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            aws_path = root / "aws.parquet"
            azure_path = root / "azure.parquet"
            out_path = root / "out.parquet"

            generate_aws_cur_parquet(rows=20, seed=5, output_path=aws_path)
            generate_azure_billing_parquet(rows=20, seed=5, output_path=azure_path)

            exit_code = normalizer_cli_main(
                [
                    "--aws-input",
                    str(aws_path),
                    "--azure-input",
                    str(azure_path),
                    "--output",
                    str(out_path),
                ]
            )
            self.assertEqual(exit_code, 0)
            self.assertEqual(pq.read_table(out_path).num_rows, 40)

            bad_exit = normalizer_cli_main(
                [
                    "--aws-input",
                    str(root / "missing.parquet"),
                    "--azure-input",
                    str(azure_path),
                    "--output",
                    str(out_path),
                ]
            )
            self.assertEqual(bad_exit, 1)


if __name__ == "__main__":
    unittest.main()
