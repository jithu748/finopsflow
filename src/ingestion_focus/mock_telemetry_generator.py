"""Generate synthetic daily active-user telemetry for unit-economics examples."""

from __future__ import annotations

import argparse
from datetime import date, timedelta
from pathlib import Path
import random
from typing import Sequence

import pyarrow as pa
import pyarrow.parquet as pq

from src.ingestion_focus._common import BUSINESS_UNITS, DEFAULT_SEED, parse_utc_date

USER_TIERS = ("Free", "Standard", "Premium")
PREMIUM_TIER = "Premium"
DEFAULT_TELEMETRY_OUTPUT = "data/raw/daily_active_users_mock.parquet"
TELEMETRY_SCHEMA = pa.schema([
    pa.field("UsageDate", pa.date32(), nullable=False),
    pa.field("BusinessUnit", pa.string(), nullable=False),
    pa.field("UserTier", pa.string(), nullable=False),
    pa.field("ActiveUsers", pa.int64(), nullable=False),
    pa.field("ApiCalls", pa.int64(), nullable=False),
])


def generate_telemetry_records(*, start_date: str | date = "2026-12-01", days: int = 30,
                               seed: int = DEFAULT_SEED) -> list[dict[str, object]]:
    """Generate one disjoint user-tier cohort per date and business unit.

    ActiveUsers is the count within that tier. Total active users are the sum
    across tiers, so users are never duplicated across tier aggregates.
    """
    if isinstance(days, bool) or not isinstance(days, int) or days < 1:
        raise ValueError("days must be a positive integer")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError("seed must be an integer")
    try:
        start = parse_utc_date(start_date).date() if isinstance(start_date, str) else start_date
        if not isinstance(start, date):
            raise ValueError("expected a date")
        if hasattr(start, "hour"):
            start = start.date()
    except ValueError as exc:
        raise ValueError(f"invalid start_date: {start_date!r}") from exc
    if not isinstance(start, date):
        raise ValueError("start_date must be an ISO date or date value")
    rng = random.Random(seed)
    records: list[dict[str, object]] = []
    for day_offset in range(days):
        usage_date = start + timedelta(days=day_offset)
        for unit in BUSINESS_UNITS:
            base = rng.randint(900, 6500)
            for tier, share in (("Free", 0.72), ("Standard", 0.23), (PREMIUM_TIER, 0.05)):
                users = int(base * share)
                calls_per_user = rng.randint(8, 24) if tier == "Free" else rng.randint(20, 80)
                records.append({"UsageDate": usage_date, "BusinessUnit": unit,
                                "UserTier": tier, "ActiveUsers": users,
                                "ApiCalls": users * calls_per_user})
    validate_telemetry_records(records)
    return records


def validate_telemetry_records(records: list[dict[str, object]]) -> None:
    """Validate fields, accepted values, and unique date/unit/tier grain."""
    seen: set[tuple[date, str, str]] = set()
    for index, row in enumerate(records):
        try:
            usage_date, unit, tier = row["UsageDate"], row["BusinessUnit"], row["UserTier"]
            if not isinstance(usage_date, date):
                raise ValueError("UsageDate must be a date")
            if unit not in BUSINESS_UNITS:
                raise ValueError(f"unsupported BusinessUnit: {unit!r}")
            if tier not in USER_TIERS:
                raise ValueError(f"unsupported UserTier: {tier!r}")
            for field in ("ActiveUsers", "ApiCalls"):
                value = row[field]
                if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                    raise ValueError(f"{field} must be a non-negative integer")
            key = (usage_date, str(unit), str(tier))
            if key in seen:
                raise ValueError("duplicate UsageDate/BusinessUnit/UserTier grain")
            seen.add(key)
        except (KeyError, ValueError) as exc:
            raise ValueError(f"invalid telemetry record {index}: {exc}") from exc


def write_telemetry_parquet(records: list[dict[str, object]], output: str | Path) -> Path:
    validate_telemetry_records(records)
    target = Path(output)
    target.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.Table.from_pylist(records, schema=TELEMETRY_SCHEMA), target, compression="snappy")
    return target


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate synthetic daily active-user telemetry.")
    parser.add_argument("--start-date", default="2026-12-01")
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--output", default=DEFAULT_TELEMETRY_OUTPUT)
    args = parser.parse_args(argv)
    records = generate_telemetry_records(start_date=args.start_date, days=args.days, seed=args.seed)
    path = write_telemetry_parquet(records, args.output)
    print(f"Generated {len(records)} synthetic telemetry rows -> {path} (seed={args.seed}; synthetic only)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
