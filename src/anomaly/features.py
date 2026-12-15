"""Validation, daily aggregation, and time-series feature preparation."""

from __future__ import annotations

from datetime import date, datetime, timezone
import math
from typing import Any, Iterable

GROUP_KEYS = ("Provider", "ServiceName", "BillingCurrency")


def as_utc_date(value: Any) -> date | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        dt = value
    elif isinstance(value, date):
        return value
    elif isinstance(value, str):
        try:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    else:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).date()


def prepare_daily_series(
    rows: Iterable[dict[str, Any]], *, cost_field: str = "EffectiveCost",
    group_by: tuple[str, ...] = (),
) -> tuple[list[dict[str, Any]], dict[str, int], int]:
    """Validate records and aggregate line items by UTC day and requested cohort."""
    allowed = {"account": "SubAccountId", "region": "RegionId"}
    invalid_group = set(group_by) - set(allowed)
    if invalid_group:
        raise ValueError(f"Unsupported grouping dimensions: {sorted(invalid_group)}")
    dimensions = GROUP_KEYS + tuple(allowed[item] for item in group_by)
    excluded = {"missing_charge_period_start": 0, "missing_cost": 0, "invalid_cost": 0,
                "missing_group_identifier": 0, "credit_records": 0,
                "adjustment_records": 0}
    aggregate: dict[tuple[Any, ...], dict[str, Any]] = {}
    input_count = 0
    for row in rows:
        line_count = int(row.get("InputRecordCount", 1))
        input_count += line_count
        # A missing charge timestamp has precedence as the exclusive exclusion
        # reason, including for credit/adjustment rows. Never infer a date from
        # another field or assign an artificial calendar day.
        day = as_utc_date(row.get("ChargePeriodStart"))
        if day is None:
            excluded["missing_charge_period_start"] += line_count
            continue
        category = row.get("ChargeCategory", "Usage")
        if category == "Credit":
            excluded["credit_records"] += line_count
            continue
        if category == "Adjustment":
            excluded["adjustment_records"] += line_count
            continue
        cost = row.get(cost_field, row.get("Cost"))
        if cost is None:
            excluded["missing_cost"] += line_count
            continue
        if isinstance(cost, bool) or not isinstance(cost, (int, float)) or not math.isfinite(cost):
            excluded["invalid_cost"] += line_count
            continue
        if any(row.get(key) is None or not str(row.get(key)).strip() for key in dimensions):
            excluded["missing_group_identifier"] += line_count
            continue
        cost_count = int(row.get("CostRecordCount", line_count))
        missing_cost_count = max(0, line_count - cost_count)
        excluded["missing_cost"] += missing_cost_count
        key = tuple(row[key] for key in dimensions) + (day, category)
        item = aggregate.setdefault(key, {**dict(zip(dimensions, key)), "Date": day,
                                           "ChargeCategory": category,
                                           "ObservedCost": 0.0, "RecordCount": 0})
        item["ObservedCost"] += float(cost)
        item["RecordCount"] += cost_count
    output = sorted(aggregate.values(), key=lambda r: tuple(str(r[k]) for k in dimensions) + (r["Date"].isoformat(), str(r["ChargeCategory"])))
    return output, excluded, input_count


def add_change_features(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Add safe day-over-day cost and percentage changes within each series."""
    previous: dict[tuple[Any, ...], float] = {}
    result = []
    for row in rows:
        key = tuple(row.get(k) for k in GROUP_KEYS) + tuple(
            row.get(k) for k in ("SubAccountId", "RegionId") if k in row
        ) + (row.get("ChargeCategory", "Usage"),)
        cost = row["ObservedCost"]
        prior = previous.get(key)
        item = dict(row)
        item["AbsoluteChange"] = None if prior is None else cost - prior
        item["PercentageChange"] = None if prior in (None, 0) else (cost - prior) / abs(prior) * 100.0
        previous[key] = cost
        result.append(item)
    return result
