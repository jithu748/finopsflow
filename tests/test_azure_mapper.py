"""Unit tests for the Azure billing export to FOCUS 1.0 mapper."""

from datetime import datetime, timezone
import json
import unittest

from src.focus_etl.azure_mapper import (
    map_azure_record_to_focus,
    map_azure_records_to_focus,
)
from src.focus_etl.normalization_utils import FOCUS_1_0_COLUMNS


def _azure_sample_row(**overrides):
    row = {
        "BillingAccountId": "ea-billing-99001122",
        "SubscriptionId": "11111111-aaaa-4444-8888-111111111111",
        "ResourceGroup": "rg-coreapp-prod-eastus",
        "PublisherType": "Azure",
        "ChargeType": "Usage",
        "PricingModel": "Reservation",
        "ServicePeriodStartDate": datetime(2026, 12, 5, 8, 0, tzinfo=timezone.utc),
        "ServicePeriodEndDate": datetime(2026, 12, 5, 9, 0, tzinfo=timezone.utc),
        "ConsumedService": "Microsoft.Compute",
        "MeterCategory": "Virtual Machines",
        "MeterSubCategory": "Dsv5 Series",
        "MeterName": "D4s v5",
        "ResourceId": "/subscriptions/11111111-aaaa-4444-8888-111111111111/resourceGroups/rg-coreapp-prod-eastus/providers/Microsoft.Compute/virtualMachines/finops-coreapp-vm-01",
        "ResourceLocation": "eastus",
        "Quantity": 2.0,
        "UnitOfMeasure": "1 Hour",
        "EffectivePrice": 0.144,
        "BillingCurrency": "USD",
        "CostInBillingCurrency": 0.384,
        "AmortizedCost": 0.288,
        "Tags": '{"BusinessUnit": "CoreApp", "Environment": "prod", "Owner": "platform-eng"}',
    }
    row.update(overrides)
    return row


class AzureMapperTests(unittest.TestCase):
    def test_maps_exact_focus_columns_and_cost_semantics(self) -> None:
        mapped = map_azure_record_to_focus(_azure_sample_row())
        self.assertEqual(tuple(mapped.keys()), FOCUS_1_0_COLUMNS)
        self.assertNotIn("ProviderName", mapped)
        self.assertNotIn("PublisherName", mapped)

        self.assertEqual(mapped["Provider"], "Azure")
        self.assertEqual(mapped["Publisher"], "Microsoft")
        self.assertEqual(mapped["InvoiceIssuer"], "Microsoft")
        self.assertEqual(mapped["BillingAccountId"], "ea-billing-99001122")
        self.assertEqual(mapped["SubAccountId"], "11111111-aaaa-4444-8888-111111111111")
        self.assertEqual(mapped["BillingCurrency"], "USD")
        self.assertEqual(mapped["BilledCost"], 0.384)
        self.assertEqual(mapped["EffectiveCost"], 0.288)
        self.assertEqual(mapped["ServiceCategory"], "Compute")
        self.assertEqual(mapped["ServiceName"], "Virtual Machines")
        self.assertEqual(mapped["ChargeCategory"], "Usage")
        self.assertEqual(mapped["PricingCategory"], "Committed")
        self.assertEqual(mapped["CommitmentDiscountType"], "Reservation")
        self.assertEqual(mapped["CommitmentDiscountStatus"], "Used")
        self.assertEqual(mapped["ResourceType"], "Microsoft.Compute/virtualMachines")
        self.assertEqual(mapped["ResourceName"], "finops-coreapp-vm-01")
        self.assertEqual(mapped["RegionId"], "eastus")
        self.assertEqual(mapped["RegionName"], "East US")
        self.assertEqual(mapped["ConsumedQuantity"], 2.0)
        self.assertEqual(mapped["PricingQuantity"], 2.0)
        self.assertEqual(mapped["PricingUnit"], "1 Hour")
        self.assertIsNone(mapped["ContractedCost"])
        self.assertIsNone(mapped["ListCost"])
        self.assertIsNone(mapped["BillingPeriodStart"])

        tags = json.loads(mapped["Tags"])
        self.assertEqual(
            tags,
            {"BusinessUnit": "CoreApp", "Environment": "prod", "Owner": "platform-eng"},
        )

    def test_maps_all_supported_azure_services_and_nested_sql_arm(self) -> None:
        cases = {
            "Virtual Machines": ("Compute", "Virtual Machines"),
            "Storage": ("Storage", "Storage"),
            "SQL Database": ("Databases", "SQL Database"),
            "Virtual Network": ("Networking", "Virtual Network"),
        }
        for category, expected in cases.items():
            mapped = map_azure_record_to_focus(_azure_sample_row(MeterCategory=category))
            self.assertEqual((mapped["ServiceCategory"], mapped["ServiceName"]), expected)

        sql_mapped = map_azure_record_to_focus(
            _azure_sample_row(
                MeterCategory="SQL Database",
                ConsumedService="Microsoft.Sql",
                ResourceId="/subscriptions/sub1/resourceGroups/rg1/providers/Microsoft.Sql/servers/srv1/databases/db1",
            )
        )
        self.assertEqual(sql_mapped["ResourceType"], "Microsoft.Sql/servers/databases")
        self.assertEqual(sql_mapped["ResourceName"], "db1")

    def test_nested_sql_database_without_server_segment_regression(self) -> None:
        mock_sql_mapped = map_azure_record_to_focus(
            _azure_sample_row(
                MeterCategory="SQL Database",
                ConsumedService="Microsoft.Sql",
                ResourceId=(
                    "/subscriptions/11111111-aaaa-4444-8888-111111111111"
                    "/resourceGroups/rg-coreapp-staging-westus2"
                    "/providers/Microsoft.Sql/servers/databases/finops-coreapp-databases-01"
                ),
            )
        )
        self.assertEqual(mock_sql_mapped["ServiceCategory"], "Databases")
        self.assertEqual(mock_sql_mapped["ServiceName"], "SQL Database")
        self.assertEqual(mock_sql_mapped["ResourceType"], "Microsoft.Sql/servers/databases")
        self.assertEqual(mock_sql_mapped["ResourceName"], "finops-coreapp-databases-01")

    def test_null_optional_fields_and_adjustment_negative_costs(self) -> None:
        adj_row = _azure_sample_row(
            ChargeType="Adjustment",
            PricingModel=None,
            ResourceId=None,
            ResourceLocation=None,
            SubscriptionId=None,
            Quantity=None,
            UnitOfMeasure=None,
            CostInBillingCurrency=-5.0,
            AmortizedCost=-5.0,
            Tags=None,
        )
        mapped = map_azure_record_to_focus(adj_row)
        self.assertEqual(mapped["ChargeCategory"], "Adjustment")
        self.assertEqual(mapped["BilledCost"], -5.0)
        self.assertEqual(mapped["EffectiveCost"], -5.0)
        self.assertIsNone(mapped["ResourceId"])
        self.assertIsNone(mapped["RegionId"])
        self.assertIsNone(mapped["SubAccountId"])
        self.assertIsNone(mapped["Tags"])

    def test_rejects_invalid_tags_missing_cost_and_bad_dates(self) -> None:
        with self.assertRaises(ValueError):
            map_azure_record_to_focus(_azure_sample_row(Tags="{invalid-json"))
        with self.assertRaises(ValueError):
            map_azure_record_to_focus(_azure_sample_row(CostInBillingCurrency=None))
        with self.assertRaises(ValueError):
            map_azure_record_to_focus(_azure_sample_row(AmortizedCost=-0.01))
        with self.assertRaises(ValueError):
            map_azure_records_to_focus(
                [
                    _azure_sample_row(
                        ServicePeriodEndDate=datetime(2026, 12, 5, 7, 0, tzinfo=timezone.utc)
                    )
                ]
            )


if __name__ == "__main__":
    unittest.main()
