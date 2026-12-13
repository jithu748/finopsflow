"""Unit tests for the AWS CUR to FOCUS 1.0 mapper."""

from datetime import datetime, timezone
import json
import unittest

from src.focus_etl.aws_mapper import (
    map_aws_record_to_focus,
    map_aws_records_to_focus,
)
from src.focus_etl.normalization_utils import FOCUS_1_0_COLUMNS


def _aws_sample_row(**overrides):
    row = {
        "identity/LineItemId": "aws-cur-42-0000001-abcdef12",
        "bill/BillingEntity": "AWS",
        "bill/PayerAccountId": "123456789012",
        "lineItem/UsageAccountId": "111122223333",
        "lineItem/LineItemType": "SavingsPlanCoveredUsage",
        "lineItem/UsageStartDate": datetime(2026, 12, 5, 8, 0, tzinfo=timezone.utc),
        "lineItem/UsageEndDate": datetime(2026, 12, 5, 9, 0, tzinfo=timezone.utc),
        "lineItem/ProductCode": "AmazonEC2",
        "product/ProductName": "AmazonEC2",
        "product/region": "us-east-1",
        "lineItem/ResourceId": "arn:aws:ec2:us-east-1:111122223333:instance/i-core00000001",
        "lineItem/UsageType": "USE1-BoxUsage:m6i.large",
        "lineItem/Operation": "RunInstances",
        "lineItem/UsageAmount": 2.0,
        "pricing/unit": "Hrs",
        "lineItem/CurrencyCode": "USD",
        "lineItem/UnblendedCost": 0.192,
        "lineItem/NetAmortizedCost": 0.144,
        "resourceTags/user:BusinessUnit": "CoreApp",
        "resourceTags/user:Environment": "prod",
        "resourceTags/user:Owner": "platform-eng",
    }
    row.update(overrides)
    return row


class AwsMapperTests(unittest.TestCase):
    def test_maps_exact_focus_columns_and_cost_semantics(self) -> None:
        mapped = map_aws_record_to_focus(_aws_sample_row())
        self.assertEqual(tuple(mapped.keys()), FOCUS_1_0_COLUMNS)
        self.assertNotIn("ProviderName", mapped)
        self.assertNotIn("PublisherName", mapped)

        self.assertEqual(mapped["Provider"], "AWS")
        self.assertEqual(mapped["Publisher"], "AWS")
        self.assertEqual(mapped["InvoiceIssuer"], "AWS")
        self.assertEqual(mapped["BillingAccountId"], "123456789012")
        self.assertEqual(mapped["SubAccountId"], "111122223333")
        self.assertEqual(mapped["BillingCurrency"], "USD")
        self.assertEqual(mapped["BilledCost"], 0.192)
        self.assertEqual(mapped["EffectiveCost"], 0.144)
        self.assertEqual(mapped["ServiceCategory"], "Compute")
        self.assertEqual(mapped["ServiceName"], "Amazon EC2")
        self.assertEqual(mapped["ChargeCategory"], "Usage")
        self.assertEqual(mapped["PricingCategory"], "Committed")
        self.assertEqual(mapped["CommitmentDiscountType"], "Savings Plan")
        self.assertEqual(mapped["CommitmentDiscountStatus"], "Used")
        self.assertEqual(mapped["ResourceType"], "ec2:instance")
        self.assertEqual(mapped["ResourceName"], "i-core00000001")
        self.assertEqual(mapped["RegionId"], "us-east-1")
        self.assertEqual(mapped["ConsumedQuantity"], 2.0)
        self.assertEqual(mapped["PricingQuantity"], 2.0)
        self.assertEqual(mapped["PricingUnit"], "Hrs")
        self.assertIsNone(mapped["ContractedCost"])
        self.assertIsNone(mapped["ListCost"])
        self.assertIsNone(mapped["BillingPeriodStart"])

        tags = json.loads(mapped["Tags"])
        self.assertEqual(
            tags,
            {"BusinessUnit": "CoreApp", "Environment": "prod", "Owner": "platform-eng"},
        )

    def test_maps_all_supported_aws_services(self) -> None:
        cases = {
            "AmazonEC2": ("Compute", "Amazon EC2"),
            "AmazonS3": ("Storage", "Amazon S3"),
            "AmazonRDS": ("Databases", "Amazon RDS"),
            "AWSLambda": ("Compute", "AWS Lambda"),
        }
        for product, expected in cases.items():
            mapped = map_aws_record_to_focus(_aws_sample_row(**{"product/ProductName": product}))
            self.assertEqual((mapped["ServiceCategory"], mapped["ServiceName"]), expected)

    def test_null_optional_fields_and_credit_negative_costs(self) -> None:
        credit_row = _aws_sample_row(
            **{
                "lineItem/LineItemType": "Credit",
                "lineItem/ResourceId": None,
                "product/region": None,
                "lineItem/UsageAccountId": None,
                "lineItem/UsageAmount": None,
                "pricing/unit": None,
                "lineItem/UnblendedCost": -12.5,
                "lineItem/NetAmortizedCost": -12.5,
                "resourceTags/user:BusinessUnit": None,
                "resourceTags/user:Environment": "",
                "resourceTags/user:Owner": None,
            }
        )
        mapped = map_aws_record_to_focus(credit_row)
        self.assertEqual(mapped["ChargeCategory"], "Credit")
        self.assertEqual(mapped["BilledCost"], -12.5)
        self.assertEqual(mapped["EffectiveCost"], -12.5)
        self.assertIsNone(mapped["ResourceId"])
        self.assertIsNone(mapped["RegionId"])
        self.assertIsNone(mapped["SubAccountId"])
        self.assertIsNone(mapped["Tags"])

    def test_rejects_missing_cost_or_invalid_dates_without_zero_fallback(self) -> None:
        with self.assertRaises(ValueError):
            map_aws_record_to_focus(_aws_sample_row(**{"lineItem/UnblendedCost": None}))
        with self.assertRaises(ValueError):
            map_aws_record_to_focus(
                _aws_sample_row(
                    **{
                        "lineItem/LineItemType": "Usage",
                        "lineItem/UnblendedCost": -1.0,
                    }
                )
            )
        with self.assertRaises(ValueError):
            map_aws_record_to_focus(
                _aws_sample_row(
                    **{
                        "lineItem/UsageEndDate": datetime(2026, 12, 5, 8, 0, tzinfo=timezone.utc)
                    }
                )
            )
        with self.assertRaises(ValueError):
            map_aws_records_to_focus([_aws_sample_row(**{"lineItem/CurrencyCode": "usd"})])


if __name__ == "__main__":
    unittest.main()
