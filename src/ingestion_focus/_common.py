"""Shared utilities for synthetic cloud billing dataset generators.

These helpers support validation, deterministic timestamp generation, and
PyArrow Parquet export for mock provider-native billing datasets (not real
cloud billing exports and not FOCUS 1.0 normalized).
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import math
from pathlib import Path
import random
from typing import Any, Callable, Iterable, Mapping, Sequence

import pyarrow as pa
import pyarrow.parquet as pq

BUSINESS_UNITS: tuple[str, ...] = ("CoreApp", "DataPlatform", "MLOps")
ENVIRONMENTS: tuple[str, ...] = ("prod", "staging", "dev")
OWNERS: tuple[str, ...] = ("platform-eng", "data-eng", "ml-infra", "app-core")
CURRENCIES: tuple[str, ...] = ("USD",)

DEFAULT_START_DATE = datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc)
DEFAULT_DAYS = 30
DEFAULT_ROW_COUNT = 1000
DEFAULT_SEED = 42


def parse_utc_date(value: str | datetime) -> datetime:
    """Parse an ISO-8601 date or datetime string into a UTC-aware datetime."""
    if isinstance(value, datetime):
        dt = value
    elif isinstance(value, str) and value.strip():
        normalized = value.strip()
        if normalized.endswith("Z"):
            normalized = normalized[:-1] + "+00:00"
        try:
            dt = datetime.fromisoformat(normalized)
        except ValueError as exc:
            raise ValueError(f"Invalid ISO-8601 date/datetime: {value!r}") from exc
    else:
        raise ValueError(f"Expected non-empty date string or datetime, got {value!r}")

    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def validate_generation_params(rows: int, days: int) -> None:
    """Validate row count and window duration parameters."""
    if isinstance(rows, bool) or not isinstance(rows, int) or rows < 0:
        raise ValueError(f"rows must be a non-negative integer, got {rows!r}")
    if isinstance(days, bool) or not isinstance(days, int) or days < 1:
        raise ValueError(f"days must be a positive integer, got {days!r}")


def generate_hourly_window(
    rng: random.Random,
    start_date: datetime,
    days: int,
) -> tuple[datetime, datetime]:
    """Generate a deterministic 1-hour UTC usage window within [start_date, start_date + days)."""
    total_hours = days * 24
    offset_hours = rng.randrange(total_hours)
    usage_start = start_date + timedelta(hours=offset_hours)
    usage_end = usage_start + timedelta(hours=1)
    return usage_start, usage_end


def validate_required_columns(
    columns: Iterable[str],
    expected_columns: Sequence[str],
) -> list[str]:
    """Return a sorted list of missing columns from a dataset schema."""
    present = set(columns)
    return sorted(col for col in expected_columns if col not in present)


def validate_required_values(
    record: Mapping[str, Any],
    required_columns: Iterable[str],
) -> list[str]:
    """Check that all required fields exist and are non-empty."""
    errors: list[str] = []
    for col in sorted(required_columns):
        value = record.get(col)
        if value is None or (isinstance(value, str) and not value.strip()):
            errors.append(f"Missing required column value: {col}")
    return errors


def validate_non_negative_number(
    record: Mapping[str, Any],
    column: str,
    *,
    strictly_positive: bool = False,
) -> list[str]:
    """Validate that a numeric field is finite and non-negative (or > 0)."""
    value = record.get(column)
    if (
        value is None
        or isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
    ):
        return [f"{column} must be a finite number, got {value!r}"]
    if strictly_positive and value <= 0:
        return [f"{column} must be > 0, got {value!r}"]
    if value < 0:
        return [f"{column} must be >= 0, got {value!r}"]
    return []


def validate_usage_window(
    record: Mapping[str, Any],
    start_col: str,
    end_col: str,
) -> list[str]:
    """Validate that start and end timestamps parse cleanly and start < end."""
    errors: list[str] = []
    parsed: dict[str, datetime] = {}
    for col in (start_col, end_col):
        raw = record.get(col)
        if raw is None:
            continue
        try:
            parsed[col] = parse_utc_date(raw)
        except ValueError as exc:
            errors.append(f"Invalid timestamp in {col}: {exc}")

    if start_col in parsed and end_col in parsed:
        if parsed[start_col] >= parsed[end_col]:
            errors.append(
                f"{start_col} ({parsed[start_col].isoformat()}) must be earlier than "
                f"{end_col} ({parsed[end_col].isoformat()})"
            )
    return errors


def validate_records_batch(
    records: Sequence[Mapping[str, Any]],
    record_validator: Callable[[Mapping[str, Any]], list[str]],
) -> None:
    """Validate every record in a batch and raise ValueError on the first failures."""
    for idx, record in enumerate(records):
        errors = record_validator(record)
        if errors:
            joined = "; ".join(errors)
            raise ValueError(f"Invalid billing record at index {idx}: {joined}")


def export_records_to_parquet(
    records: Sequence[Mapping[str, Any]],
    schema: pa.Schema,
    output_path: str | Path,
) -> Path:
    """Write validated records to a Parquet file using an explicit PyArrow schema."""
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    table = pa.Table.from_pylist(list(records), schema=schema)
    pq.write_table(table, target, compression="snappy")
    return target


def build_cli_parser(description: str, default_output: str) -> argparse.ArgumentParser:
    """Create a standard CLI parser for mock billing dataset generators."""
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument(
        "--rows",
        type=int,
        default=DEFAULT_ROW_COUNT,
        help=f"Number of billing line items to generate (default: {DEFAULT_ROW_COUNT}).",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=DEFAULT_SEED,
        help=f"Random seed for reproducible generation (default: {DEFAULT_SEED}).",
    )
    parser.add_argument(
        "--output",
        type=str,
        default=default_output,
        help=f"Output Parquet file path (default: {default_output}).",
    )
    parser.add_argument(
        "--start-date",
        type=str,
        default="2026-12-01",
        help="UTC start date in YYYY-MM-DD or ISO-8601 format (default: 2026-12-01).",
    )
    parser.add_argument(
        "--days",
        type=int,
        default=DEFAULT_DAYS,
        help=f"Number of days in the usage window (default: {DEFAULT_DAYS}).",
    )
    return parser
