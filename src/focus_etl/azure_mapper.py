"""Microsoft Azure billing export to FOCUS 1.0 mapper."""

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

AZURE_REQUIRED_SOURCE_COLUMNS: tuple[str, ...] = (
    "BillingAccountId",
    "PublisherType",
    "MeterCategory",
    "MeterName",
    "ServicePeriodStartDate",
    "ServicePeriodEndDate",
    "BillingCurrency",
    "CostInBillingCurrency",
    "AmortizedCost",
)

AZURE_SERVICE_MAP: Mapping[str, tuple[str, str]] = {
    "Virtual Machines": ("Compute", "Virtual Machines"),
    "Storage": ("Storage", "Storage"),
    "SQL Database": ("Databases", "SQL Database"),
    "Virtual Network": ("Networking", "Virtual Network"),
}

AZURE_REGION_NAMES: Mapping[str, str] = {
    "eastus": "East US",
    "westus2": "West US 2",
    "westeurope": "West Europe",
    "centralindia": "Central India",
}


def _parse_azure_resource_id(
    resource_id: str | None,
    consumed_service: str | None,
) -> tuple[str | None, str | None]:
    """Extract (ResourceType, ResourceName) from an Azure ARM ResourceId."""
    if not resource_id:
        return None, None
    segments = [seg for seg in resource_id.strip("/").split("/") if seg]
    if not segments:
        return None, None

    resource_name = segments[-1]
    if "providers" in segments:
        provider_idx = segments.index("providers")
        provider_tail = segments[provider_idx + 1 :]
        if len(provider_tail) >= 3:
            namespace = provider_tail[0]
            # Handle nested ARM resource types (e.g. Microsoft.Sql/servers/databases)
            type_parts = provider_tail[1:-1]
            # Standard nested ARM paths alternate type/name before the final resource name;
            # synthetic 2-part paths omit the parent instance segment (type1/type2/name).
            if len(type_parts) == 1:
                return f"{namespace}/{type_parts[0]}", resource_name
            if len(type_parts) == 2:
                return f"{namespace}/{'/'.join(type_parts)}", resource_name
            if len(type_parts) >= 3 and len(type_parts) % 2 == 1:
                nested_types = "/".join(type_parts[i] for i in range(0, len(type_parts), 2))
                return f"{namespace}/{nested_types}", resource_name
            return f"{namespace}/{type_parts[0]}", resource_name

    if isinstance(consumed_service, str) and consumed_service.strip():
        return consumed_service.strip(), resource_name
    return None, resource_name


def _map_azure_charge_and_pricing(
    charge_type: str | None,
    pricing_model: str | None,
) -> tuple[str, str | None, str | None, str | None, str | None, str | None]:
    """Map Azure ChargeType and PricingModel to FOCUS charge and commitment fields.

    Returns:
        (ChargeCategory, PricingCategory, ChargeFrequency,
         CommitmentDiscountStatus, CommitmentDiscountCategory, CommitmentDiscountType)
    """
    normalized_charge = (charge_type or "Usage").strip()
    if normalized_charge not in {"Usage", "Purchase", "Tax", "Credit", "Adjustment"}:
        raise ValueError(f"Unsupported Azure ChargeType: {charge_type!r}")

    if normalized_charge in {"Credit", "Adjustment", "Tax"}:
        return (normalized_charge, None, None, None, None, None)

    if normalized_charge == "Purchase":
        return ("Purchase", "Standard", "One-Time", None, None, None)

    normalized_model = (pricing_model or "OnDemand").strip()
    if normalized_model == "OnDemand":
        return ("Usage", "Standard", "Usage-Based", None, None, None)
    if normalized_model == "Reservation":
        return ("Usage", "Committed", "Usage-Based", "Used", "Usage", "Reservation")
    if normalized_model == "SavingsPlan":
        return ("Usage", "Committed", "Usage-Based", "Used", "Spend", "Savings Plan")
    if normalized_model == "Spot":
        return ("Usage", "Dynamic", "Usage-Based", None, None, None)
    raise ValueError(f"Unsupported Azure PricingModel: {pricing_model!r}")


def validate_azure_source_columns(columns: Iterable[str]) -> list[str]:
    """Return missing required Azure billing source columns."""
    present = set(columns)
    return sorted(col for col in AZURE_REQUIRED_SOURCE_COLUMNS if col not in present)


def map_azure_record_to_focus(record: Mapping[str, Any]) -> dict[str, Any]:
    """Transform a single Azure billing export record into the FOCUS 1.0 schema."""
    missing_cols = validate_azure_source_columns(record.keys())
    if missing_cols:
        raise ValueError(
            f"Missing required Azure billing source columns: {', '.join(missing_cols)}"
        )

    billing_account_id = require_non_empty_string(
        record.get("BillingAccountId"), "BillingAccountId"
    )
    publisher_type = require_non_empty_string(
        record.get("PublisherType"), "PublisherType"
    )
    if publisher_type not in {"Azure", "Marketplace"}:
        raise ValueError(f"Unsupported Azure PublisherType: {publisher_type!r}")
    publisher = "Microsoft" if publisher_type == "Azure" else "Marketplace"

    meter_category = require_non_empty_string(
        record.get("MeterCategory"), "MeterCategory"
    )
    meter_name = require_non_empty_string(record.get("MeterName"), "MeterName")
    service_category, service_name = AZURE_SERVICE_MAP.get(
        meter_category, ("Other", meter_category)
    )

    charge_start = parse_utc_timestamp(
        record.get("ServicePeriodStartDate"), "ServicePeriodStartDate"
    )
    charge_end = parse_utc_timestamp(
        record.get("ServicePeriodEndDate"), "ServicePeriodEndDate"
    )

    currency = require_non_empty_string(
        record.get("BillingCurrency"), "BillingCurrency"
    )
    if not is_valid_currency_code(currency):
        raise ValueError(f"Invalid Azure BillingCurrency: {currency!r}")

    billed_cost = require_finite_float(
        record.get("CostInBillingCurrency"), "CostInBillingCurrency"
    )
    effective_cost = require_finite_float(
        record.get("AmortizedCost"), "AmortizedCost"
    )

    (
        charge_category,
        pricing_category,
        charge_frequency,
        cd_status,
        cd_category,
        cd_type,
    ) = _map_azure_charge_and_pricing(
        record.get("ChargeType"),
        record.get("PricingModel"),
    )

    raw_quantity = record.get("Quantity")
    quantity = (
        require_finite_float(raw_quantity, "Quantity")
        if raw_quantity is not None
        else None
    )

    raw_unit = record.get("UnitOfMeasure")
    unit = raw_unit.strip() if isinstance(raw_unit, str) and raw_unit.strip() else None

    raw_resource_id = record.get("ResourceId")
    resource_id = (
        raw_resource_id.strip()
        if isinstance(raw_resource_id, str) and raw_resource_id.strip()
        else None
    )
    resource_type, resource_name = _parse_azure_resource_id(
        resource_id,
        record.get("ConsumedService"),
    )

    raw_region = record.get("ResourceLocation")
    region_id = (
        raw_region.strip() if isinstance(raw_region, str) and raw_region.strip() else None
    )
    region_name = AZURE_REGION_NAMES.get(region_id) if region_id else None

    raw_sub_id = record.get("SubscriptionId")
    sub_account_id = (
        raw_sub_id.strip() if isinstance(raw_sub_id, str) and raw_sub_id.strip() else None
    )

    meter_subcat = record.get("MeterSubCategory")
    if isinstance(meter_subcat, str) and meter_subcat.strip():
        charge_description = f"{meter_category} - {meter_subcat.strip()}: {meter_name}"
    else:
        charge_description = f"{meter_category}: {meter_name}"

    tags_json = normalize_json_tags(record.get("Tags"), field_name="Tags")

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
            "ConsumedQuantity": quantity,
            "ConsumedUnit": unit,
            "EffectiveCost": effective_cost,
            "InvoiceIssuer": "Microsoft",
            "PricingCategory": pricing_category,
            "PricingQuantity": quantity,
            "PricingUnit": unit,
            "Provider": "Azure",
            "Publisher": publisher,
            "RegionId": region_id,
            "RegionName": region_name,
            "ResourceId": resource_id,
            "ResourceName": resource_name,
            "ResourceType": resource_type,
            "ServiceCategory": service_category,
            "ServiceName": service_name,
            "SubAccountId": sub_account_id,
            "Tags": tags_json,
        }
    )

    errors = validate_focus_normalized_record(focus_row)
    if errors:
        raise ValueError(f"Mapped Azure record failed FOCUS validation: {'; '.join(errors)}")
    return focus_row


def map_azure_records_to_focus(records: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Transform a sequence of Azure billing records into normalized FOCUS 1.0 records."""
    normalized: list[dict[str, Any]] = []
    for idx, record in enumerate(records):
        try:
            normalized.append(map_azure_record_to_focus(record))
        except ValueError as exc:
            raise ValueError(f"Azure billing record {idx} mapping failed: {exc}") from exc
    return normalized
