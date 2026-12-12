"""Synthetic AWS Cost & Usage Report (CUR) mock dataset generator.

Generates provider-native mock AWS CUR line items for EC2, S3, RDS, and Lambda,
validates record integrity, and exports datasets to Parquet via PyArrow.

Note: Generated datasets are synthetic mock data for development and testing.
They are not real AWS billing exports and are not FOCUS 1.0 normalized.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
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

AWS_PROVIDER_NAME = "AWS"
DEFAULT_AWS_OUTPUT = "data/raw/aws_cur_mock.parquet"

AWS_PAYER_ACCOUNT_ID = "123456789012"
AWS_LINKED_ACCOUNTS: Mapping[str, str] = {
    "CoreApp": "111122223333",
    "DataPlatform": "444455556666",
    "MLOps": "777788889999",
}

AWS_REGIONS: Mapping[str, str] = {
    "us-east-1": "USE1",
    "us-west-2": "USW2",
    "eu-west-1": "EUW1",
    "ap-south-1": "APS1",
}

SUPPORTED_AWS_SERVICES: frozenset[str] = frozenset(
    {"AmazonEC2", "AmazonS3", "AmazonRDS", "AWSLambda"}
)

AWS_CUR_COLUMNS: tuple[str, ...] = (
    "identity/LineItemId",
    "bill/BillingEntity",
    "bill/PayerAccountId",
    "lineItem/UsageAccountId",
    "lineItem/LineItemType",
    "lineItem/UsageStartDate",
    "lineItem/UsageEndDate",
    "lineItem/ProductCode",
    "product/ProductName",
    "product/region",
    "lineItem/ResourceId",
    "lineItem/UsageType",
    "lineItem/Operation",
    "lineItem/UsageAmount",
    "pricing/unit",
    "lineItem/CurrencyCode",
    "lineItem/UnblendedCost",
    "lineItem/NetAmortizedCost",
    "resourceTags/user:BusinessUnit",
    "resourceTags/user:Environment",
    "resourceTags/user:Owner",
)

REQUIRED_AWS_CUR_COLUMNS: frozenset[str] = frozenset(AWS_CUR_COLUMNS)

AWS_CUR_ARROW_SCHEMA = pa.schema(
    [
        pa.field("identity/LineItemId", pa.string(), nullable=False),
        pa.field("bill/BillingEntity", pa.string(), nullable=False),
        pa.field("bill/PayerAccountId", pa.string(), nullable=False),
        pa.field("lineItem/UsageAccountId", pa.string(), nullable=False),
        pa.field("lineItem/LineItemType", pa.string(), nullable=False),
        pa.field("lineItem/UsageStartDate", pa.timestamp("us", tz="+00:00"), nullable=False),
        pa.field("lineItem/UsageEndDate", pa.timestamp("us", tz="+00:00"), nullable=False),
        pa.field("lineItem/ProductCode", pa.string(), nullable=False),
        pa.field("product/ProductName", pa.string(), nullable=False),
        pa.field("product/region", pa.string(), nullable=False),
        pa.field("lineItem/ResourceId", pa.string(), nullable=False),
        pa.field("lineItem/UsageType", pa.string(), nullable=False),
        pa.field("lineItem/Operation", pa.string(), nullable=False),
        pa.field("lineItem/UsageAmount", pa.float64(), nullable=False),
        pa.field("pricing/unit", pa.string(), nullable=False),
        pa.field("lineItem/CurrencyCode", pa.string(), nullable=False),
        pa.field("lineItem/UnblendedCost", pa.float64(), nullable=False),
        pa.field("lineItem/NetAmortizedCost", pa.float64(), nullable=False),
        pa.field("resourceTags/user:BusinessUnit", pa.string(), nullable=False),
        pa.field("resourceTags/user:Environment", pa.string(), nullable=False),
        pa.field("resourceTags/user:Owner", pa.string(), nullable=False),
    ]
)


@dataclass(frozen=True)
class AwsMeterProfile:
    """Billing meter definition for an AWS service usage pattern."""

    service_name: str
    usage_type_suffix: str
    operation: str
    unit: str
    min_quantity: float
    max_quantity: float
    unit_rate: float
    supports_commitment: bool


AWS_SERVICE_PROFILES: Mapping[str, tuple[AwsMeterProfile, ...]] = {
    "AmazonEC2": (
        AwsMeterProfile("AmazonEC2", "BoxUsage:m6i.large", "RunInstances", "Hrs", 0.25, 4.0, 0.096, True),
        AwsMeterProfile("AmazonEC2", "BoxUsage:c6i.xlarge", "RunInstances", "Hrs", 0.5, 4.0, 0.170, True),
        AwsMeterProfile("AmazonEC2", "BoxUsage:r6i.2xlarge", "RunInstances", "Hrs", 0.5, 2.0, 0.504, True),
    ),
    "AmazonS3": (
        AwsMeterProfile("AmazonS3", "TimedStorage-ByteHrs", "StandardStorage", "GB-Mo", 50.0, 2500.0, 0.023, False),
        AwsMeterProfile("AmazonS3", "Requests-Tier1", "PutObject", "Requests", 1000.0, 50000.0, 0.000005, False),
        AwsMeterProfile("AmazonS3", "DataTransfer-Out-Bytes", "GetObject", "GB", 5.0, 200.0, 0.09, False),
    ),
    "AmazonRDS": (
        AwsMeterProfile("AmazonRDS", "InstanceUsage:db.r6g.large", "CreateDBInstance", "Hrs", 0.5, 2.0, 0.26, True),
        AwsMeterProfile("AmazonRDS", "InstanceUsage:db.m6g.xlarge", "CreateDBInstance", "Hrs", 0.5, 2.0, 0.35, True),
        AwsMeterProfile("AmazonRDS", "GP3-StorageUsage", "CreateDBInstance", "GB-Mo", 40.0, 800.0, 0.115, False),
    ),
    "AWSLambda": (
        AwsMeterProfile("AWSLambda", "Lambda-GB-Second", "Invoke", "Lambda-GB-Second", 2500.0, 300000.0, 0.00001667, True),
        AwsMeterProfile("AWSLambda", "Request", "Invoke", "Requests", 10000.0, 1200000.0, 0.0000002, False),
    ),
}

_AWS_SERVICE_CHOICES: tuple[str, ...] = ("AmazonEC2", "AmazonS3", "AmazonRDS", "AWSLambda")
_AWS_SERVICE_WEIGHTS: tuple[float, ...] = (0.40, 0.25, 0.20, 0.15)


def _build_aws_resource_id(
    service_name: str,
    region: str,
    account_id: str,
    business_unit: str,
    slot: int,
) -> str:
    bu_slug = business_unit.lower()
    if service_name == "AmazonEC2":
        return f"arn:aws:ec2:{region}:{account_id}:instance/i-{bu_slug[:4]}{slot:08x}"
    if service_name == "AmazonS3":
        return f"arn:aws:s3:::finopsflow-{bu_slug}-{region}-lake-{slot:02d}"
    if service_name == "AmazonRDS":
        return f"arn:aws:rds:{region}:{account_id}:db:finops-{bu_slug}-pg-{slot:02d}"
    return f"arn:aws:lambda:{region}:{account_id}:function:finops-{bu_slug}-fn-{slot:02d}"


def validate_aws_columns(columns: Iterable[str]) -> list[str]:
    """Return a sorted list of missing AWS CUR source columns."""
    return validate_required_columns(columns, AWS_CUR_COLUMNS)


def validate_aws_record(record: Mapping[str, Any]) -> list[str]:
    """Validate a single mock AWS CUR record and return any error messages."""
    errors = validate_required_values(record, REQUIRED_AWS_CUR_COLUMNS)

    provider = record.get("bill/BillingEntity")
    if provider is not None and provider != AWS_PROVIDER_NAME:
        errors.append(f"Unsupported bill/BillingEntity: {provider!r}")

    service_name = record.get("product/ProductName")
    if service_name is not None and service_name not in SUPPORTED_AWS_SERVICES:
        errors.append(f"Unsupported product/ProductName: {service_name!r}")

    product_code = record.get("lineItem/ProductCode")
    if (
        service_name is not None
        and product_code is not None
        and product_code != service_name
    ):
        errors.append(
            f"lineItem/ProductCode ({product_code!r}) must match "
            f"product/ProductName ({service_name!r})"
        )

    currency = record.get("lineItem/CurrencyCode")
    if currency is not None and currency not in CURRENCIES:
        errors.append(f"Unsupported lineItem/CurrencyCode: {currency!r}")

    errors.extend(
        validate_non_negative_number(record, "lineItem/UsageAmount", strictly_positive=True)
    )
    errors.extend(validate_non_negative_number(record, "lineItem/UnblendedCost"))
    errors.extend(validate_non_negative_number(record, "lineItem/NetAmortizedCost"))

    unblended = record.get("lineItem/UnblendedCost")
    net_amortized = record.get("lineItem/NetAmortizedCost")
    if (
        isinstance(unblended, (int, float))
        and not isinstance(unblended, bool)
        and isinstance(net_amortized, (int, float))
        and not isinstance(net_amortized, bool)
        and net_amortized > unblended
    ):
        errors.append(
            f"lineItem/NetAmortizedCost ({net_amortized}) cannot exceed "
            f"lineItem/UnblendedCost ({unblended})"
        )

    errors.extend(
        validate_usage_window(record, "lineItem/UsageStartDate", "lineItem/UsageEndDate")
    )
    return errors


def validate_aws_records(records: Sequence[Mapping[str, Any]]) -> None:
    """Validate all records in an AWS CUR dataset, raising ValueError on failure."""
    validate_records_batch(records, validate_aws_record)


def generate_aws_billing_records(
    rows: int = DEFAULT_ROW_COUNT,
    seed: int = DEFAULT_SEED,
    start_date: str | datetime = DEFAULT_START_DATE,
    days: int = DEFAULT_DAYS,
) -> list[dict[str, Any]]:
    """Generate reproducible synthetic AWS CUR-style billing records."""
    validate_generation_params(rows, days)
    window_start = parse_utc_date(start_date)
    rng = random.Random(seed)
    region_names = tuple(AWS_REGIONS.keys())
    records: list[dict[str, Any]] = []

    for idx in range(rows):
        service_name = rng.choices(_AWS_SERVICE_CHOICES, weights=_AWS_SERVICE_WEIGHTS, k=1)[0]
        meter = rng.choice(AWS_SERVICE_PROFILES[service_name])
        region = rng.choice(region_names)
        region_code = AWS_REGIONS[region]
        business_unit = rng.choice(BUSINESS_UNITS)
        environment = rng.choice(ENVIRONMENTS)
        owner = rng.choice(OWNERS)
        usage_account_id = AWS_LINKED_ACCOUNTS[business_unit]
        usage_start, usage_end = generate_hourly_window(rng, window_start, days)

        resource_slot = rng.randint(1, 6)
        resource_id = _build_aws_resource_id(
            service_name=service_name,
            region=region,
            account_id=usage_account_id,
            business_unit=business_unit,
            slot=resource_slot,
        )

        usage_amount = round(rng.uniform(meter.min_quantity, meter.max_quantity), 4)
        # Simulate occasional workload spikes (roughly 3% of line items).
        if rng.random() < 0.03:
            usage_amount = round(usage_amount * rng.uniform(2.5, 5.0), 4)

        unblended_cost = round(usage_amount * meter.unit_rate, 6)

        if meter.supports_commitment and rng.random() < 0.30:
            line_item_type = rng.choice(("SavingsPlanCoveredUsage", "DiscountedUsage"))
            discount_factor = rng.uniform(0.68, 0.88)
            net_amortized_cost = round(unblended_cost * discount_factor, 6)
        else:
            line_item_type = "Usage"
            net_amortized_cost = unblended_cost

        line_item_id = f"aws-cur-{seed}-{idx:07d}-{rng.getrandbits(32):08x}"

        records.append(
            {
                "identity/LineItemId": line_item_id,
                "bill/BillingEntity": AWS_PROVIDER_NAME,
                "bill/PayerAccountId": AWS_PAYER_ACCOUNT_ID,
                "lineItem/UsageAccountId": usage_account_id,
                "lineItem/LineItemType": line_item_type,
                "lineItem/UsageStartDate": usage_start,
                "lineItem/UsageEndDate": usage_end,
                "lineItem/ProductCode": service_name,
                "product/ProductName": service_name,
                "product/region": region,
                "lineItem/ResourceId": resource_id,
                "lineItem/UsageType": f"{region_code}-{meter.usage_type_suffix}",
                "lineItem/Operation": meter.operation,
                "lineItem/UsageAmount": usage_amount,
                "pricing/unit": meter.unit,
                "lineItem/CurrencyCode": CURRENCIES[0],
                "lineItem/UnblendedCost": unblended_cost,
                "lineItem/NetAmortizedCost": net_amortized_cost,
                "resourceTags/user:BusinessUnit": business_unit,
                "resourceTags/user:Environment": environment,
                "resourceTags/user:Owner": owner,
            }
        )

    validate_aws_records(records)
    return records


def export_aws_records_to_parquet(
    records: Sequence[Mapping[str, Any]],
    output_path: str | Path = DEFAULT_AWS_OUTPUT,
) -> Path:
    """Validate and export mock AWS CUR records to a Parquet file."""
    validate_aws_records(records)
    return export_records_to_parquet(records, AWS_CUR_ARROW_SCHEMA, output_path)


def generate_aws_cur_parquet(
    rows: int = DEFAULT_ROW_COUNT,
    seed: int = DEFAULT_SEED,
    output_path: str | Path = DEFAULT_AWS_OUTPUT,
    start_date: str | datetime = DEFAULT_START_DATE,
    days: int = DEFAULT_DAYS,
) -> tuple[list[dict[str, Any]], Path]:
    """Generate, validate, and export mock AWS CUR data to Parquet."""
    records = generate_aws_billing_records(
        rows=rows,
        seed=seed,
        start_date=start_date,
        days=days,
    )
    written_path = export_aws_records_to_parquet(records, output_path)
    return records, written_path


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint for generating synthetic AWS CUR Parquet datasets."""
    parser = build_cli_parser(
        description="Generate synthetic AWS CUR-style mock billing data as Parquet.",
        default_output=DEFAULT_AWS_OUTPUT,
    )
    args = parser.parse_args(argv)
    records, written_path = generate_aws_cur_parquet(
        rows=args.rows,
        seed=args.seed,
        output_path=args.output,
        start_date=args.start_date,
        days=args.days,
    )
    total_billed = sum(row["lineItem/UnblendedCost"] for row in records)
    total_effective = sum(row["lineItem/NetAmortizedCost"] for row in records)
    services = sorted({row["product/ProductName"] for row in records})
    print(
        f"Generated {len(records)} synthetic AWS CUR rows (seed={args.seed}) -> {written_path}\n"
        f"Services: {', '.join(services) if services else 'none'} | "
        f"UnblendedCost=${total_billed:,.4f} | NetAmortizedCost=${total_effective:,.4f}\n"
        "Note: Synthetic provider-style mock data only (not real AWS data, not FOCUS 1.0 normalized)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
