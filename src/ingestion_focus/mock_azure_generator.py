"""Synthetic Microsoft Azure billing export mock dataset generator.

Generates provider-native mock Azure usage billing records for Virtual Machines,
Storage, SQL Database, and networking (Virtual Network), validates record
integrity, and exports datasets to Parquet via PyArrow.

Note: Generated datasets are synthetic mock data for development and testing.
They are not real Microsoft Azure billing exports and are not FOCUS 1.0 normalized.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import json
from pathlib import Path
import random
from typing import Any, Iterable, Mapping, Sequence

import pyarrow as pa

from src.ingestion_focus._common import (
    BUSINESS_UNITS,
    CURRENCIES,
    DEFAULT_DAYS,
    DEFAULT_ROW_COUNT,
    DEFAULT_SEED,
    DEFAULT_START_DATE,
    ENVIRONMENTS,
    OWNERS,
    build_cli_parser,
    export_records_to_parquet,
    generate_hourly_window,
    parse_utc_date,
    validate_generation_params,
    validate_non_negative_number,
    validate_records_batch,
    validate_required_columns,
    validate_required_values,
    validate_usage_window,
)

AZURE_PROVIDER_NAME = "Azure"
DEFAULT_AZURE_OUTPUT = "data/raw/azure_billing_mock.parquet"

AZURE_BILLING_ACCOUNT_ID = "ea-billing-99001122"
AZURE_SUBSCRIPTIONS: Mapping[str, str] = {
    "CoreApp": "11111111-aaaa-4444-8888-111111111111",
    "DataPlatform": "22222222-bbbb-4444-8888-222222222222",
    "MLOps": "33333333-cccc-4444-8888-333333333333",
}

AZURE_REGIONS: tuple[str, ...] = ("eastus", "westus2", "westeurope", "centralindia")

SUPPORTED_AZURE_METER_CATEGORIES: frozenset[str] = frozenset(
    {"Virtual Machines", "Storage", "SQL Database", "Virtual Network"}
)

AZURE_BILLING_COLUMNS: tuple[str, ...] = (
    "BillingAccountId",
    "SubscriptionId",
    "ResourceGroup",
    "PublisherType",
    "ChargeType",
    "PricingModel",
    "ServicePeriodStartDate",
    "ServicePeriodEndDate",
    "ConsumedService",
    "MeterCategory",
    "MeterSubCategory",
    "MeterName",
    "ResourceId",
    "ResourceLocation",
    "Quantity",
    "UnitOfMeasure",
    "EffectivePrice",
    "BillingCurrency",
    "CostInBillingCurrency",
    "AmortizedCost",
    "Tags",
)

REQUIRED_AZURE_BILLING_COLUMNS: frozenset[str] = frozenset(AZURE_BILLING_COLUMNS)

AZURE_BILLING_ARROW_SCHEMA = pa.schema(
    [
        pa.field("BillingAccountId", pa.string(), nullable=False),
        pa.field("SubscriptionId", pa.string(), nullable=False),
        pa.field("ResourceGroup", pa.string(), nullable=False),
        pa.field("PublisherType", pa.string(), nullable=False),
        pa.field("ChargeType", pa.string(), nullable=False),
        pa.field("PricingModel", pa.string(), nullable=False),
        pa.field("ServicePeriodStartDate", pa.timestamp("us", tz="+00:00"), nullable=False),
        pa.field("ServicePeriodEndDate", pa.timestamp("us", tz="+00:00"), nullable=False),
        pa.field("ConsumedService", pa.string(), nullable=False),
        pa.field("MeterCategory", pa.string(), nullable=False),
        pa.field("MeterSubCategory", pa.string(), nullable=False),
        pa.field("MeterName", pa.string(), nullable=False),
        pa.field("ResourceId", pa.string(), nullable=False),
        pa.field("ResourceLocation", pa.string(), nullable=False),
        pa.field("Quantity", pa.float64(), nullable=False),
        pa.field("UnitOfMeasure", pa.string(), nullable=False),
        pa.field("EffectivePrice", pa.float64(), nullable=False),
        pa.field("BillingCurrency", pa.string(), nullable=False),
        pa.field("CostInBillingCurrency", pa.float64(), nullable=False),
        pa.field("AmortizedCost", pa.float64(), nullable=False),
        pa.field("Tags", pa.string(), nullable=False),
    ]
)


@dataclass(frozen=True)
class AzureMeterProfile:
    """Billing meter definition for an Azure service usage pattern."""

    meter_category: str
    consumed_service: str
    resource_type: str
    meter_subcategory: str
    meter_name: str
    unit_of_measure: str
    min_quantity: float
    max_quantity: float
    unit_price: float
    supports_commitment: bool


AZURE_METER_PROFILES: Mapping[str, tuple[AzureMeterProfile, ...]] = {
    "Virtual Machines": (
        AzureMeterProfile(
            "Virtual Machines",
            "Microsoft.Compute",
            "virtualMachines",
            "Dsv5 Series",
            "D4s v5",
            "1 Hour",
            0.25,
            4.0,
            0.192,
            True,
        ),
        AzureMeterProfile(
            "Virtual Machines",
            "Microsoft.Compute",
            "virtualMachines",
            "Esv5 Series",
            "E8s v5",
            "1 Hour",
            0.5,
            2.0,
            0.504,
            True,
        ),
        AzureMeterProfile(
            "Virtual Machines",
            "Microsoft.Compute",
            "virtualMachines",
            "Fsv2 Series",
            "F4s v2",
            "1 Hour",
            0.25,
            4.0,
            0.169,
            True,
        ),
    ),
    "Storage": (
        AzureMeterProfile(
            "Storage",
            "Microsoft.Storage",
            "storageAccounts",
            "Blob Storage",
            "Hot LRS Data Stored",
            "1 GB/Month",
            50.0,
            3000.0,
            0.0184,
            False,
        ),
        AzureMeterProfile(
            "Storage",
            "Microsoft.Storage",
            "storageAccounts",
            "Blob Storage",
            "Write Operations",
            "10K Transactions",
            10.0,
            500.0,
            0.055,
            False,
        ),
        AzureMeterProfile(
            "Storage",
            "Microsoft.Storage",
            "disks",
            "Managed Disks",
            "Premium SSD P10 Disks",
            "1 GB/Month",
            32.0,
            1024.0,
            0.132,
            False,
        ),
    ),
    "SQL Database": (
        AzureMeterProfile(
            "SQL Database",
            "Microsoft.Sql",
            "servers/databases",
            "Single Database",
            "General Purpose - Compute Gen5",
            "1 vCore Hour",
            1.0,
            8.0,
            0.252,
            True,
        ),
        AzureMeterProfile(
            "SQL Database",
            "Microsoft.Sql",
            "servers/databases",
            "Single Database",
            "Business Critical - Storage",
            "1 GB/Month",
            32.0,
            512.0,
            0.25,
            False,
        ),
    ),
    "Virtual Network": (
        AzureMeterProfile(
            "Virtual Network",
            "Microsoft.Network",
            "natGateways",
            "NAT Gateway",
            "Data Processed",
            "1 GB",
            10.0,
            600.0,
            0.045,
            False,
        ),
        AzureMeterProfile(
            "Virtual Network",
            "Microsoft.Network",
            "loadBalancers",
            "Load Balancer",
            "Standard Load Balancer Rules",
            "1 Hour",
            0.5,
            2.0,
            0.025,
            False,
        ),
        AzureMeterProfile(
            "Virtual Network",
            "Microsoft.Network",
            "virtualNetworks",
            "Bandwidth",
            "Inter-Region Data Transfer Out",
            "1 GB",
            5.0,
            350.0,
            0.087,
            False,
        ),
    ),
}

_AZURE_CATEGORY_CHOICES: tuple[str, ...] = (
    "Virtual Machines",
    "Storage",
    "SQL Database",
    "Virtual Network",
)
_AZURE_CATEGORY_WEIGHTS: tuple[float, ...] = (0.40, 0.25, 0.20, 0.15)


def _build_azure_resource_id(
    subscription_id: str,
    resource_group: str,
    meter: AzureMeterProfile,
    business_unit: str,
    slot: int,
) -> str:
    bu_slug = business_unit.lower()
    short_type = meter.resource_type.split("/")[-1].lower()
    resource_name = f"finops-{bu_slug}-{short_type}-{slot:02d}"
    return (
        f"/subscriptions/{subscription_id}/resourceGroups/{resource_group}"
        f"/providers/{meter.consumed_service}/{meter.resource_type}/{resource_name}"
    )


def validate_azure_columns(columns: Iterable[str]) -> list[str]:
    """Return a sorted list of missing Azure billing source columns."""
    return validate_required_columns(columns, AZURE_BILLING_COLUMNS)


def validate_azure_record(record: Mapping[str, Any]) -> list[str]:
    """Validate a single mock Azure billing record and return any error messages."""
    errors = validate_required_values(record, REQUIRED_AZURE_BILLING_COLUMNS)

    provider = record.get("PublisherType")
    if provider is not None and provider != AZURE_PROVIDER_NAME:
        errors.append(f"Unsupported PublisherType: {provider!r}")

    meter_category = record.get("MeterCategory")
    if (
        meter_category is not None
        and meter_category not in SUPPORTED_AZURE_METER_CATEGORIES
    ):
        errors.append(f"Unsupported MeterCategory: {meter_category!r}")

    currency = record.get("BillingCurrency")
    if currency is not None and currency not in CURRENCIES:
        errors.append(f"Unsupported BillingCurrency: {currency!r}")

    errors.extend(validate_non_negative_number(record, "Quantity", strictly_positive=True))
    errors.extend(validate_non_negative_number(record, "EffectivePrice"))
    errors.extend(validate_non_negative_number(record, "CostInBillingCurrency"))
    errors.extend(validate_non_negative_number(record, "AmortizedCost"))

    billed_cost = record.get("CostInBillingCurrency")
    amortized_cost = record.get("AmortizedCost")
    if (
        isinstance(billed_cost, (int, float))
        and not isinstance(billed_cost, bool)
        and isinstance(amortized_cost, (int, float))
        and not isinstance(amortized_cost, bool)
        and amortized_cost > billed_cost
    ):
        errors.append(
            f"AmortizedCost ({amortized_cost}) cannot exceed "
            f"CostInBillingCurrency ({billed_cost})"
        )

    errors.extend(
        validate_usage_window(record, "ServicePeriodStartDate", "ServicePeriodEndDate")
    )

    raw_tags = record.get("Tags")
    if isinstance(raw_tags, str) and raw_tags.strip():
        try:
            parsed_tags = json.loads(raw_tags)
        except json.JSONDecodeError as exc:
            errors.append(f"Tags must be valid JSON: {exc}")
        else:
            if not isinstance(parsed_tags, dict) or not parsed_tags:
                errors.append("Tags JSON must decode to a non-empty object")
            elif not parsed_tags.get("BusinessUnit"):
                errors.append("Tags JSON must include a non-empty BusinessUnit")

    return errors


def validate_azure_records(records: Sequence[Mapping[str, Any]]) -> None:
    """Validate all records in an Azure billing dataset, raising ValueError on failure."""
    validate_records_batch(records, validate_azure_record)


def generate_azure_billing_records(
    rows: int = DEFAULT_ROW_COUNT,
    seed: int = DEFAULT_SEED,
    start_date: str | datetime = DEFAULT_START_DATE,
    days: int = DEFAULT_DAYS,
) -> list[dict[str, Any]]:
    """Generate reproducible synthetic Azure-style billing records."""
    validate_generation_params(rows, days)
    window_start = parse_utc_date(start_date)
    rng = random.Random(seed)
    records: list[dict[str, Any]] = []

    for _ in range(rows):
        meter_category = rng.choices(
            _AZURE_CATEGORY_CHOICES,
            weights=_AZURE_CATEGORY_WEIGHTS,
            k=1,
        )[0]
        meter = rng.choice(AZURE_METER_PROFILES[meter_category])
        region = rng.choice(AZURE_REGIONS)
        business_unit = rng.choice(BUSINESS_UNITS)
        environment = rng.choice(ENVIRONMENTS)
        owner = rng.choice(OWNERS)

        subscription_id = AZURE_SUBSCRIPTIONS[business_unit]
        resource_group = f"rg-{business_unit.lower()}-{environment}-{region}"
        usage_start, usage_end = generate_hourly_window(rng, window_start, days)

        resource_slot = rng.randint(1, 6)
        resource_id = _build_azure_resource_id(
            subscription_id=subscription_id,
            resource_group=resource_group,
            meter=meter,
            business_unit=business_unit,
            slot=resource_slot,
        )

        quantity = round(rng.uniform(meter.min_quantity, meter.max_quantity), 4)
        if rng.random() < 0.03:
            quantity = round(quantity * rng.uniform(2.5, 5.0), 4)

        billed_cost = round(quantity * meter.unit_price, 6)

        if meter.supports_commitment and rng.random() < 0.30:
            pricing_model = rng.choice(("Reservation", "SavingsPlan"))
            discount_factor = rng.uniform(0.66, 0.88)
            effective_price = round(meter.unit_price * discount_factor, 6)
            amortized_cost = round(billed_cost * discount_factor, 6)
        else:
            pricing_model = "OnDemand"
            effective_price = round(meter.unit_price, 6)
            amortized_cost = billed_cost

        tags_json = json.dumps(
            {
                "BusinessUnit": business_unit,
                "Environment": environment,
                "Owner": owner,
            },
            sort_keys=True,
        )

        records.append(
            {
                "BillingAccountId": AZURE_BILLING_ACCOUNT_ID,
                "SubscriptionId": subscription_id,
                "ResourceGroup": resource_group,
                "PublisherType": AZURE_PROVIDER_NAME,
                "ChargeType": "Usage",
                "PricingModel": pricing_model,
                "ServicePeriodStartDate": usage_start,
                "ServicePeriodEndDate": usage_end,
                "ConsumedService": meter.consumed_service,
                "MeterCategory": meter.meter_category,
                "MeterSubCategory": meter.meter_subcategory,
                "MeterName": meter.meter_name,
                "ResourceId": resource_id,
                "ResourceLocation": region,
                "Quantity": quantity,
                "UnitOfMeasure": meter.unit_of_measure,
                "EffectivePrice": effective_price,
                "BillingCurrency": CURRENCIES[0],
                "CostInBillingCurrency": billed_cost,
                "AmortizedCost": amortized_cost,
                "Tags": tags_json,
            }
        )

    validate_azure_records(records)
    return records


def export_azure_records_to_parquet(
    records: Sequence[Mapping[str, Any]],
    output_path: str | Path = DEFAULT_AZURE_OUTPUT,
) -> Path:
    """Validate and export mock Azure billing records to a Parquet file."""
    validate_azure_records(records)
    return export_records_to_parquet(records, AZURE_BILLING_ARROW_SCHEMA, output_path)


def generate_azure_billing_parquet(
    rows: int = DEFAULT_ROW_COUNT,
    seed: int = DEFAULT_SEED,
    output_path: str | Path = DEFAULT_AZURE_OUTPUT,
    start_date: str | datetime = DEFAULT_START_DATE,
    days: int = DEFAULT_DAYS,
) -> tuple[list[dict[str, Any]], Path]:
    """Generate, validate, and export mock Azure billing data to Parquet."""
    records = generate_azure_billing_records(
        rows=rows,
        seed=seed,
        start_date=start_date,
        days=days,
    )
    written_path = export_azure_records_to_parquet(records, output_path)
    return records, written_path


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint for generating synthetic Azure billing Parquet datasets."""
    parser = build_cli_parser(
        description="Generate synthetic Azure-style mock billing data as Parquet.",
        default_output=DEFAULT_AZURE_OUTPUT,
    )
    args = parser.parse_args(argv)
    records, written_path = generate_azure_billing_parquet(
        rows=args.rows,
        seed=args.seed,
        output_path=args.output,
        start_date=args.start_date,
        days=args.days,
    )
    total_billed = sum(row["CostInBillingCurrency"] for row in records)
    total_effective = sum(row["AmortizedCost"] for row in records)
    services = sorted({row["MeterCategory"] for row in records})
    print(
        f"Generated {len(records)} synthetic Azure billing rows (seed={args.seed}) -> {written_path}\n"
        f"Services: {', '.join(services) if services else 'none'} | "
        f"CostInBillingCurrency=${total_billed:,.4f} | AmortizedCost=${total_effective:,.4f}\n"
        "Note: Synthetic provider-style mock data only (not real Azure data, not FOCUS 1.0 normalized)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
