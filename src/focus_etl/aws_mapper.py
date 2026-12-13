"""AWS Cost & Usage Report (CUR) to FOCUS 1.0 mapper."""

from __future__ import annotations

from typing import Any, Iterable, Mapping, Sequence

from src.focus_etl.normalization_utils import (
    empty_focus_record,
    is_valid_currency_code,
    normalize_json_tags,
    parse_utc_timestamp,
    require_finite_float,
    require_non_empty_string,
    validate_focus_normalized_record,
)

AWS_REQUIRED_SOURCE_COLUMNS: tuple[str, ...] = (
    "bill/PayerAccountId",
    "bill/BillingEntity",
    "product/ProductName",
    "lineItem/UsageStartDate",
    "lineItem/UsageEndDate",
    "lineItem/CurrencyCode",
    "lineItem/UnblendedCost",
    "lineItem/NetAmortizedCost",
)

AWS_SERVICE_MAP: Mapping[str, tuple[str, str]] = {
    "AmazonEC2": ("Compute", "Amazon EC2"),
    "AmazonS3": ("Storage", "Amazon S3"),
    "AmazonRDS": ("Databases", "Amazon RDS"),
    "AWSLambda": ("Compute", "AWS Lambda"),
}

AWS_REGION_NAMES: Mapping[str, str] = {
    "us-east-1": "US East (N. Virginia)",
    "us-west-2": "US West (Oregon)",
    "eu-west-1": "Europe (Ireland)",
    "ap-south-1": "Asia Pacific (Mumbai)",
}

AWS_TAG_PREFIX = "resourceTags/user:"


def _parse_aws_resource_arn(resource_id: str | None) -> tuple[str | None, str | None]:
    """Extract (ResourceType, ResourceName) from an AWS ARN or resource identifier."""
    if not resource_id:
        return None, None
    if not resource_id.startswith("arn:"):
        return None, resource_id

    parts = resource_id.split(":", 5)
    if len(parts) < 6:
        return None, resource_id

    service = parts[2]
    resource_part = parts[5]
    if service == "s3" and "/" not in resource_part and ":" not in resource_part:
        return "s3:bucket", resource_part

    if "/" in resource_part:
        res_type, res_name = resource_part.split("/", 1)
        return f"{service}:{res_type}", res_name
    if ":" in resource_part:
        res_type, res_name = resource_part.split(":", 1)
        return f"{service}:{res_type}", res_name
    return service, resource_part


def _map_aws_line_item_type(
    line_item_type: str | None,
) -> tuple[str, str | None, str | None, str | None, str | None, str | None]:
    """Map AWS lineItem/LineItemType to FOCUS charge and commitment columns.

    Returns:
        (ChargeCategory, PricingCategory, ChargeFrequency,
         CommitmentDiscountStatus, CommitmentDiscountCategory, CommitmentDiscountType)
    """
    normalized = (line_item_type or "Usage").strip()
    if normalized == "Usage":
        return ("Usage", "Standard", "Usage-Based", None, None, None)
    if normalized == "SavingsPlanCoveredUsage":
        return ("Usage", "Committed", "Usage-Based", "Used", "Spend", "Savings Plan")
    if normalized == "DiscountedUsage":
        return ("Usage", "Committed", "Usage-Based", "Used", "Usage", "Reserved Instance")
    if normalized == "Credit":
        return ("Credit", None, None, None, None, None)
    if normalized == "Tax":
        return ("Tax", None, None, None, None, None)
    if normalized in {"Adjustment", "Refund"}:
        return ("Adjustment", None, None, None, None, None)
    if normalized in {"Fee", "RIFee", "SavingsPlanUpfrontFee", "SavingsPlanRecurringFee"}:
        frequency = "One-Time" if "Upfront" in normalized else "Recurring"
        return ("Purchase", "Standard", frequency, None, None, None)
    raise ValueError(f"Unsupported AWS lineItem/LineItemType: {line_item_type!r}")


def _extract_aws_tags(record: Mapping[str, Any]) -> str | None:
    """Collect resourceTags/user:* columns into a canonical JSON object string."""
    tags: dict[str, str] = {}
    for key, value in record.items():
        if not key.startswith(AWS_TAG_PREFIX):
            continue
        if value is None:
            continue
        val_str = str(value).strip()
        if not val_str:
            continue
        tag_name = key[len(AWS_TAG_PREFIX) :].strip()
        if tag_name:
            tags[tag_name] = val_str
    return normalize_json_tags(tags, field_name="resourceTags/user:*")


def validate_aws_source_columns(columns: Iterable[str]) -> list[str]:
    """Return missing required AWS CUR source columns."""
    present = set(columns)
    return sorted(col for col in AWS_REQUIRED_SOURCE_COLUMNS if col not in present)


def map_aws_record_to_focus(record: Mapping[str, Any]) -> dict[str, Any]:
    """Transform a single AWS CUR-style record into the FOCUS 1.0 schema."""
    missing_cols = validate_aws_source_columns(record.keys())
    if missing_cols:
        raise ValueError(f"Missing required AWS CUR source columns: {', '.join(missing_cols)}")

    billing_account_id = require_non_empty_string(
        record.get("bill/PayerAccountId"), "bill/PayerAccountId"
    )
    billing_entity = require_non_empty_string(
        record.get("bill/BillingEntity"), "bill/BillingEntity"
    )
    if billing_entity not in {"AWS", "AWS Marketplace"}:
        raise ValueError(f"Unsupported AWS bill/BillingEntity: {billing_entity!r}")

    product_name = require_non_empty_string(
        record.get("product/ProductName"), "product/ProductName"
    )
    service_category, service_name = AWS_SERVICE_MAP.get(
        product_name, ("Other", product_name)
    )

    charge_start = parse_utc_timestamp(
        record.get("lineItem/UsageStartDate"), "lineItem/UsageStartDate"
    )
    charge_end = parse_utc_timestamp(
        record.get("lineItem/UsageEndDate"), "lineItem/UsageEndDate"
    )

    currency = require_non_empty_string(
        record.get("lineItem/CurrencyCode"), "lineItem/CurrencyCode"
    )
    if not is_valid_currency_code(currency):
        raise ValueError(f"Invalid AWS lineItem/CurrencyCode: {currency!r}")

    billed_cost = require_finite_float(
        record.get("lineItem/UnblendedCost"), "lineItem/UnblendedCost"
    )
    effective_cost = require_finite_float(
        record.get("lineItem/NetAmortizedCost"), "lineItem/NetAmortizedCost"
    )

    (
        charge_category,
        pricing_category,
        charge_frequency,
        cd_status,
        cd_category,
        cd_type,
    ) = _map_aws_line_item_type(record.get("lineItem/LineItemType"))

    raw_usage_amount = record.get("lineItem/UsageAmount")
    usage_amount = (
        require_finite_float(raw_usage_amount, "lineItem/UsageAmount")
        if raw_usage_amount is not None
        else None
    )

    raw_unit = record.get("pricing/unit")
    usage_unit = raw_unit.strip() if isinstance(raw_unit, str) and raw_unit.strip() else None

    raw_resource_id = record.get("lineItem/ResourceId")
    resource_id = (
        raw_resource_id.strip()
        if isinstance(raw_resource_id, str) and raw_resource_id.strip()
        else None
    )
    resource_type, resource_name = _parse_aws_resource_arn(resource_id)

    raw_region = record.get("product/region")
    region_id = (
        raw_region.strip() if isinstance(raw_region, str) and raw_region.strip() else None
    )
    region_name = AWS_REGION_NAMES.get(region_id) if region_id else None

    raw_sub_account = record.get("lineItem/UsageAccountId")
    sub_account_id = (
        raw_sub_account.strip()
        if isinstance(raw_sub_account, str) and raw_sub_account.strip()
        else None
    )

    operation = record.get("lineItem/Operation")
    usage_type = record.get("lineItem/UsageType")
    desc_parts = [service_name]
    if isinstance(operation, str) and operation.strip():
        desc_parts.append(operation.strip())
    if isinstance(usage_type, str) and usage_type.strip():
        desc_parts.append(f"({usage_type.strip()})")
    charge_description = " - ".join(desc_parts[:2]) + (
        f" {desc_parts[2]}" if len(desc_parts) > 2 else ""
    )

    focus_row = empty_focus_record()
    focus_row.update(
        {
            "BilledCost": billed_cost,
            "BillingAccountId": billing_account_id,
            "BillingCurrency": currency,
            "ChargeCategory": charge_category,
            "ChargeDescription": charge_description,
            "ChargeFrequency": charge_frequency,
            "ChargePeriodEnd": charge_end,
            "ChargePeriodStart": charge_start,
            "CommitmentDiscountCategory": cd_category,
            "CommitmentDiscountStatus": cd_status,
            "CommitmentDiscountType": cd_type,
            "ConsumedQuantity": usage_amount,
            "ConsumedUnit": usage_unit,
            "EffectiveCost": effective_cost,
            "InvoiceIssuer": "AWS",
            "PricingCategory": pricing_category,
            "PricingQuantity": usage_amount,
            "PricingUnit": usage_unit,
            "Provider": "AWS",
            "Publisher": billing_entity,
            "RegionId": region_id,
            "RegionName": region_name,
            "ResourceId": resource_id,
            "ResourceName": resource_name,
            "ResourceType": resource_type,
            "ServiceCategory": service_category,
            "ServiceName": service_name,
            "SubAccountId": sub_account_id,
            "Tags": _extract_aws_tags(record),
        }
    )

    errors = validate_focus_normalized_record(focus_row)
    if errors:
        raise ValueError(f"Mapped AWS record failed FOCUS validation: {'; '.join(errors)}")
    return focus_row


def map_aws_records_to_focus(records: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Transform a sequence of AWS CUR records into normalized FOCUS 1.0 records."""
    normalized: list[dict[str, Any]] = []
    for idx, record in enumerate(records):
        try:
            normalized.append(map_aws_record_to_focus(record))
        except ValueError as exc:
            raise ValueError(f"AWS CUR record {idx} mapping failed: {exc}") from exc
    return normalized
