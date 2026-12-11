"""Unit tests for the FOCUS 1.0 schema contract and validator."""

import unittest

from src.focus_etl.schema import (
    FOCUS_COLUMNS,
    validate_focus_columns,
    validate_focus_record,
)


def _sample_record(**overrides):
    record = {
        "ChargePeriodStart": "2026-12-05T00:00:00Z",
        "ChargePeriodEnd": "2026-12-05T01:00:00Z",
        "ProviderName": "AWS",
        "BillingAccountId": "123456789012",
        "SubAccountId": "111122223333",
        "ServiceCategory": "Compute",
        "ServiceName": "Virtual Machines",
        "ResourceId": "i-0abc123def456",
        "RegionId": "us-east-1",
        "ChargeCategory": "Usage",
        "EffectiveCost": 1.25,
        "BilledCost": 1.25,
        "BillingCurrency": "USD",
        "UsageQuantity": 2.0,
        "UsageUnit": "Hours",
        "BusinessUnit": "CoreApp",
    }
    record.update(overrides)
    return record


class FocusSchemaTests(unittest.TestCase):
    def test_validate_focus_columns_complete(self) -> None:
        self.assertEqual(validate_focus_columns(FOCUS_COLUMNS), [])

    def test_validate_focus_columns_missing(self) -> None:
        partial = [col for col in FOCUS_COLUMNS if col != "EffectiveCost"]
        self.assertEqual(validate_focus_columns(partial), ["EffectiveCost"])

    def test_validate_focus_record_valid(self) -> None:
        self.assertEqual(validate_focus_record(_sample_record()), [])
        self.assertEqual(validate_focus_record(_sample_record(ProviderName="Azure")), [])

    def test_validate_focus_record_rejects_invalid_values(self) -> None:
        errors = validate_focus_record(
            _sample_record(
                ProviderName="UnknownCloud",
                ServiceCategory="Other",
                EffectiveCost=-5.0,
                BilledCost=True,
                BusinessUnit="",
            )
        )
        self.assertEqual(len(errors), 5)


if __name__ == "__main__":
    unittest.main()
