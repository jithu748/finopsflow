"""Shared FOCUS 1.0 schema definitions, mapping helpers, and data quality validators."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import math
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

import pyarrow as pa
import pyarrow.parquet as pq

FOCUS_1_0_COLUMNS: tuple[str, ...] = (
    "AvailabilityZone",
    "BilledCost",
    "BillingAccountId",
    "BillingAccountName",
    "BillingCurrency",
    "BillingPeriodEnd",
    "BillingPeriodStart",
    "ChargeCategory",
    "ChargeClass",
    "ChargeDescription",
    "ChargeFrequency",
    "ChargePeriodEnd",
    "ChargePeriodStart",
    "CommitmentDiscountCategory",
    "CommitmentDiscountId",
    "CommitmentDiscountName",
    "CommitmentDiscountStatus",
    "CommitmentDiscountType",
    "ConsumedQuantity",
    "ConsumedUnit",
    "ContractedCost",
    "ContractedUnitPrice",
    "EffectiveCost",
    "InvoiceIssuer",
    "ListCost",
    "ListUnitPrice",
    "PricingCategory",
    "PricingQuantity",
    "PricingUnit",
    "Provider",
    "Publisher",
    "RegionId",
    "RegionName",
    "ResourceId",
    "ResourceName",
    "ResourceType",
    "ServiceCategory",
    "ServiceName",
    "SkuId",
    "SkuPriceId",
    "SubAccountId",
    "SubAccountName",
    "Tags",
)

# Mandatory FOCUS 1.0 columns that can be populated accurately from Day 2 raw datasets.
# BillingPeriodStart, BillingPeriodEnd, ContractedCost, and ListCost are mandatory in
# FOCUS 1.0, but remain null here because the raw mock exports omit them.
POPULATED_MANDATORY_FOCUS_COLUMNS: frozenset[str] = frozenset(
    {
        "BilledCost",
        "BillingAccountId",
        "BillingCurrency",
        "ChargeCategory",
        "ChargeDescription",
        "ChargePeriodEnd",
        "ChargePeriodStart",
        "EffectiveCost",
        "InvoiceIssuer",
        "Provider",
        "Publisher",
        "ServiceCategory",
        "ServiceName",
    }
)

MISSING_SOURCE_MANDATORY_FOCUS_COLUMNS: tuple[str, ...] = (
    "BillingPeriodStart",
    "BillingPeriodEnd",
    "ContractedCost",
    "ListCost",
)

SUPPORTED_PROVIDERS: frozenset[str] = frozenset({"AWS", "Azure"})

SUPPORTED_CHARGE_CATEGORIES: frozenset[str] = frozenset(
    {"Usage", "Purchase", "Tax", "Credit", "Adjustment"}
)

CREDIT_OR_ADJUSTMENT_CATEGORIES: frozenset[str] = frozenset({"Credit", "Adjustment"})

SUPPORTED_CHARGE_FREQUENCIES: frozenset[str] = frozenset(
    {"One-Time", "Recurring", "Usage-Based"}
)

SUPPORTED_PRICING_CATEGORIES: frozenset[str] = frozenset(
    {"Standard", "Committed", "Dynamic", "Other"}
)

SUPPORTED_SERVICE_CATEGORIES: frozenset[str] = frozenset(
    {
        "Compute",
        "Storage",
        "Databases",
        "Networking",
        "Analytics",
        "AI and Machine Learning",
        "Management and Governance",
        "Security",
        "Other",
    }
)

NUMERIC_FOCUS_COLUMNS: tuple[str, ...] = (
    "BilledCost",
    "EffectiveCost",
    "ContractedCost",
    "ContractedUnitPrice",
    "ListCost",
    "ListUnitPrice",
    "ConsumedQuantity",
    "PricingQuantity",
)

FOCUS_1_0_ARROW_SCHEMA = pa.schema(
    [
        pa.field("AvailabilityZone", pa.string(), nullable=True),
        pa.field("BilledCost", pa.float64(), nullable=False),
        pa.field("BillingAccountId", pa.string(), nullable=False),
        pa.field("BillingAccountName", pa.string(), nullable=True),
        pa.field("BillingCurrency", pa.string(), nullable=False),
        pa.field("BillingPeriodEnd", pa.timestamp("us", tz="+00:00"), nullable=True),
        pa.field("BillingPeriodStart", pa.timestamp("us", tz="+00:00"), nullable=True),
        pa.field("ChargeCategory", pa.string(), nullable=False),
        pa.field("ChargeClass", pa.string(), nullable=True),
        pa.field("ChargeDescription", pa.string(), nullable=False),
        pa.field("ChargeFrequency", pa.string(), nullable=True),
        pa.field("ChargePeriodEnd", pa.timestamp("us", tz="+00:00"), nullable=False),
        pa.field("ChargePeriodStart", pa.timestamp("us", tz="+00:00"), nullable=False),
        pa.field("CommitmentDiscountCategory", pa.string(), nullable=True),
        pa.field("CommitmentDiscountId", pa.string(), nullable=True),
        pa.field("CommitmentDiscountName", pa.string(), nullable=True),
        pa.field("CommitmentDiscountStatus", pa.string(), nullable=True),
        pa.field("CommitmentDiscountType", pa.string(), nullable=True),
        pa.field("ConsumedQuantity", pa.float64(), nullable=True),
        pa.field("ConsumedUnit", pa.string(), nullable=True),
        pa.field("ContractedCost", pa.float64(), nullable=True),
        pa.field("ContractedUnitPrice", pa.float64(), nullable=True),
        pa.field("EffectiveCost", pa.float64(), nullable=False),
        pa.field("InvoiceIssuer", pa.string(), nullable=False),
        pa.field("ListCost", pa.float64(), nullable=True),
        pa.field("ListUnitPrice", pa.float64(), nullable=True),
        pa.field("PricingCategory", pa.string(), nullable=True),
        pa.field("PricingQuantity", pa.float64(), nullable=True),
        pa.field("PricingUnit", pa.string(), nullable=True),
        pa.field("Provider", pa.string(), nullable=False),
        pa.field("Publisher", pa.string(), nullable=False),
        pa.field("RegionId", pa.string(), nullable=True),
        pa.field("RegionName", pa.string(), nullable=True),
        pa.field("ResourceId", pa.string(), nullable=True),
        pa.field("ResourceName", pa.string(), nullable=True),
        pa.field("ResourceType", pa.string(), nullable=True),
        pa.field("ServiceCategory", pa.string(), nullable=False),
        pa.field("ServiceName", pa.string(), nullable=False),
        pa.field("SkuId", pa.string(), nullable=True),
        pa.field("SkuPriceId", pa.string(), nullable=True),
        pa.field("SubAccountId", pa.string(), nullable=True),
        pa.field("SubAccountName", pa.string(), nullable=True),
        pa.field("Tags", pa.string(), nullable=True),
    ]
)


def empty_focus_record() -> dict[str, Any]:
    """Return a dictionary initialized with all FOCUS 1.0 columns set to None."""
    return {column: None for column in FOCUS_1_0_COLUMNS}


def parse_utc_timestamp(value: Any, field_name: str) -> datetime:
    """Parse a datetime or ISO-8601 timestamp string into a UTC-aware datetime."""
    if isinstance(value, datetime):
        dt = value
    elif isinstance(value, str) and value.strip():
        normalized = value.strip()
        if normalized.endswith("Z"):
            normalized = normalized[:-1] + "+00:00"
        try:
            dt = datetime.fromisoformat(normalized)
        except ValueError as exc:
            raise ValueError(f"Invalid timestamp for {field_name}: {value!r}") from exc
    else:
        raise ValueError(f"Missing or invalid timestamp for {field_name}: {value!r}")

    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def require_non_empty_string(value: Any, field_name: str) -> str:
    """Validate that a source field is a non-empty string."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Missing or blank required string field {field_name}: {value!r}")
    return value.strip()


def require_finite_float(value: Any, field_name: str) -> float:
    """Validate that a source numeric field is a finite int/float (not bool)."""
    if (
        value is None
        or isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
    ):
        raise ValueError(f"Invalid numeric field {field_name}: {value!r}")
    return float(value)


def normalize_json_tags(raw_tags: Any, field_name: str = "Tags") -> str | None:
    """Validate and canonically serialize a JSON tags object string or mapping."""
    if raw_tags is None:
        return None
    if isinstance(raw_tags, Mapping):
        if not raw_tags:
            return None
        cleaned = {str(k): str(v) for k, v in raw_tags.items() if v is not None and str(v).strip()}
        return json.dumps(cleaned, sort_keys=True) if cleaned else None
    if isinstance(raw_tags, str):
        stripped = raw_tags.strip()
        if not stripped:
            return None
        try:
            parsed = json.loads(stripped)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON in {field_name}: {exc}") from exc
        if not isinstance(parsed, dict):
            raise ValueError(f"{field_name} must decode to a JSON object, got {type(parsed).__name__}")
        return json.dumps(parsed, sort_keys=True) if parsed else None
    raise ValueError(f"Unsupported type for {field_name}: {type(raw_tags).__name__}")


def is_valid_currency_code(code: Any) -> bool:
    """Return True if value is a 3-letter uppercase ISO-4217-style currency code."""
    return isinstance(code, str) and len(code) == 3 and code.isascii() and code.isalpha() and code.isupper()


def validate_focus_normalized_columns(columns: Iterable[str]) -> list[str]:
    """Return a sorted list of missing FOCUS 1.0 columns."""
    present = set(columns)
    return sorted(col for col in FOCUS_1_0_COLUMNS if col not in present)


def validate_focus_normalized_record(record: Mapping[str, Any]) -> list[str]:
    """Validate a normalized FOCUS 1.0 record against schema and data quality rules."""
    errors: list[str] = []

    missing_cols = validate_focus_normalized_columns(record.keys())
    if missing_cols:
        errors.append(f"Missing FOCUS columns: {', '.join(missing_cols)}")

    for col in sorted(POPULATED_MANDATORY_FOCUS_COLUMNS):
        value = record.get(col)
        if value is None or (isinstance(value, str) and not value.strip()):
            errors.append(f"Null or empty mandatory field: {col}")

    provider = record.get("Provider")
    if provider is not None and provider not in SUPPORTED_PROVIDERS:
        errors.append(f"Invalid Provider: {provider!r}")

    currency = record.get("BillingCurrency")
    if currency is not None and not is_valid_currency_code(currency):
        errors.append(f"Invalid BillingCurrency: {currency!r}")

    charge_category = record.get("ChargeCategory")
    if charge_category is not None and charge_category not in SUPPORTED_CHARGE_CATEGORIES:
        errors.append(f"Invalid ChargeCategory: {charge_category!r}")

    charge_frequency = record.get("ChargeFrequency")
    if charge_frequency is not None and charge_frequency not in SUPPORTED_CHARGE_FREQUENCIES:
        errors.append(f"Invalid ChargeFrequency: {charge_frequency!r}")

    pricing_category = record.get("PricingCategory")
    if pricing_category is not None and pricing_category not in SUPPORTED_PRICING_CATEGORIES:
        errors.append(f"Invalid PricingCategory: {pricing_category!r}")

    if charge_category == "Usage":
        if record.get("PricingQuantity") is None:
            errors.append("PricingQuantity is required when ChargeCategory is 'Usage'")
        if not isinstance(record.get("PricingUnit"), str) or not str(record.get("PricingUnit")).strip():
            errors.append("PricingUnit is required when ChargeCategory is 'Usage'")

    service_category = record.get("ServiceCategory")
    if service_category is not None and service_category not in SUPPORTED_SERVICE_CATEGORIES:
        errors.append(f"Invalid ServiceCategory: {service_category!r}")

    for num_col in NUMERIC_FOCUS_COLUMNS:
        num_val = record.get(num_col)
        if num_val is None:
            continue
        if (
            isinstance(num_val, bool)
            or not isinstance(num_val, (int, float))
            or not math.isfinite(num_val)
        ):
            errors.append(f"{num_col} must be a finite number, got {num_val!r}")

    for cost_col in ("BilledCost", "EffectiveCost"):
        cost_val = record.get(cost_col)
        if (
            isinstance(cost_val, (int, float))
            and not isinstance(cost_val, bool)
            and math.isfinite(cost_val)
            and cost_val < 0
            and charge_category not in CREDIT_OR_ADJUSTMENT_CATEGORIES
        ):
            errors.append(
                f"Negative {cost_col} ({cost_val}) is only valid for Credit/Adjustment, "
                f"got ChargeCategory={charge_category!r}"
            )

    parsed_periods: dict[str, datetime] = {}
    for ts_col in ("ChargePeriodStart", "ChargePeriodEnd", "BillingPeriodStart", "BillingPeriodEnd"):
        raw_ts = record.get(ts_col)
        if raw_ts is None:
            continue
        try:
            parsed_periods[ts_col] = parse_utc_timestamp(raw_ts, ts_col)
        except ValueError as exc:
            errors.append(str(exc))

    if "ChargePeriodStart" in parsed_periods and "ChargePeriodEnd" in parsed_periods:
        if parsed_periods["ChargePeriodStart"] >= parsed_periods["ChargePeriodEnd"]:
            errors.append(
                "ChargePeriodStart must be earlier than ChargePeriodEnd "
                f"({parsed_periods['ChargePeriodStart'].isoformat()} >= "
                f"{parsed_periods['ChargePeriodEnd'].isoformat()})"
            )

    if "BillingPeriodStart" in parsed_periods and "BillingPeriodEnd" in parsed_periods:
        if parsed_periods["BillingPeriodStart"] >= parsed_periods["BillingPeriodEnd"]:
            errors.append("BillingPeriodStart must be earlier than BillingPeriodEnd")

    for res_col in ("ResourceId", "ResourceName", "ResourceType"):
        res_val = record.get(res_col)
        if res_val is not None and (not isinstance(res_val, str) or not res_val.strip()):
            errors.append(f"{res_col} cannot be blank when provided: {res_val!r}")

    raw_tags = record.get("Tags")
    if raw_tags is not None:
        try:
            normalize_json_tags(raw_tags, "Tags")
        except ValueError as exc:
            errors.append(str(exc))

    return errors


def validate_focus_normalized_records(records: Sequence[Mapping[str, Any]]) -> None:
    """Validate all normalized FOCUS 1.0 records, raising ValueError with details."""
    for idx, record in enumerate(records):
        errors = validate_focus_normalized_record(record)
        if errors:
            raise ValueError(f"Normalized FOCUS record {idx} failed validation: {'; '.join(errors)}")


def align_focus_records_to_table(records: Sequence[Mapping[str, Any]]) -> pa.Table:
    """Align normalized records to the explicit FOCUS 1.0 PyArrow schema."""
    aligned: list[dict[str, Any]] = []
    for record in records:
        row = empty_focus_record()
        for col in FOCUS_1_0_COLUMNS:
            row[col] = record.get(col)
        aligned.append(row)
    return pa.Table.from_pylist(aligned, schema=FOCUS_1_0_ARROW_SCHEMA)


def write_focus_parquet(
    records: Sequence[Mapping[str, Any]],
    output_path: str | Path,
) -> Path:
    """Validate, schema-align, and write normalized FOCUS 1.0 records to Parquet."""
    validate_focus_normalized_records(records)
    table = align_focus_records_to_table(records)
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(table, target, compression="snappy")
    return target
