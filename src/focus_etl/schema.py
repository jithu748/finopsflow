"""Canonical FOCUS 1.0 schema definitions and validation helpers."""

from __future__ import annotations

from typing import Any, Iterable, Mapping

FOCUS_COLUMNS: tuple[str, ...] = (
    "ChargePeriodStart",
    "ChargePeriodEnd",
    "ProviderName",
    "BillingAccountId",
    "SubAccountId",
    "ServiceCategory",
    "ServiceName",
    "ResourceId",
    "RegionId",
    "ChargeCategory",
    "EffectiveCost",
    "BilledCost",
    "BillingCurrency",
    "UsageQuantity",
    "UsageUnit",
    "BusinessUnit",
)

REQUIRED_FOCUS_COLUMNS: frozenset[str] = frozenset(
    {
        "ChargePeriodStart",
        "ChargePeriodEnd",
        "ProviderName",
        "BillingAccountId",
        "ServiceCategory",
        "ServiceName",
        "ChargeCategory",
        "EffectiveCost",
        "BilledCost",
        "BillingCurrency",
        "BusinessUnit",
    }
)

SUPPORTED_PROVIDERS: frozenset[str] = frozenset({"AWS", "Azure"})

SUPPORTED_SERVICE_CATEGORIES: frozenset[str] = frozenset(
    {"Compute", "Storage", "Database", "Networking", "Analytics"}
)


def validate_focus_columns(columns: Iterable[str]) -> list[str]:
    """Return a sorted list of missing FOCUS 1.0 schema columns."""
    present = set(columns)
    return sorted(col for col in FOCUS_COLUMNS if col not in present)


def validate_focus_record(record: Mapping[str, Any]) -> list[str]:
    """Validate a single FOCUS 1.0 billing record and return any error messages."""
    errors: list[str] = []

    for col in sorted(REQUIRED_FOCUS_COLUMNS):
        value = record.get(col)
        if value is None or (isinstance(value, str) and not value.strip()):
            errors.append(f"Missing required column value: {col}")

    provider = record.get("ProviderName")
    if provider is not None and provider not in SUPPORTED_PROVIDERS:
        errors.append(f"Unsupported ProviderName: {provider!r}")

    category = record.get("ServiceCategory")
    if category is not None and category not in SUPPORTED_SERVICE_CATEGORIES:
        errors.append(f"Unsupported ServiceCategory: {category!r}")

    for cost_col in ("EffectiveCost", "BilledCost"):
        cost_value = record.get(cost_col)
        if cost_value is not None and (
            isinstance(cost_value, bool)
            or not isinstance(cost_value, (int, float))
            or cost_value < 0
        ):
            errors.append(f"{cost_col} must be a non-negative number, got {cost_value!r}")

    return errors
