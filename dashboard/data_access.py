"""Read-only access and filtering helpers for the FinOps dashboard."""

from __future__ import annotations

from datetime import date, datetime
import json
from pathlib import Path
from typing import Any, Iterable


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_FOCUS_PARQUET = ROOT / "data" / "processed" / "focus_normalized.parquet"
DEFAULT_DBT_DATABASE = ROOT / "data" / "processed" / "finopsflow_units.duckdb"
DBT_TABLES = {"unit_economics": "daily_unit_economics", "data_quality": "daily_cost_data_quality"}
DBT_REQUIRED_COLUMNS = {
    "daily_unit_economics": {
        "usage_date", "business_unit", "billing_currency", "positive_usage_cost", "credit_cost",
        "adjustment_cost", "source_record_count", "excluded_credit_adjustment_count",
        "total_active_users", "premium_active_users", "api_calls",
        "match_status", "cost_per_active_user", "cost_per_premium_user",
    },
    "daily_cost_data_quality": {
        "source_name", "usage_date", "business_unit", "billing_currency", "primary_status",
        "quality_classification", "validation_flags", "attribution_status", "charge_category",
        "user_tier", "record_count", "effective_cost_amount",
    },
}
OLAP_REPORTS = (
    "daily_spending",
    "monthly_spending",
    "effective_by_provider",
    "provider_service_breakdown",
    "cost_by_service",
)


def load_olap(parquet_path: str | Path = DEFAULT_FOCUS_PARQUET) -> dict[str, Any]:
    """Load only dashboard-used OLAP reports through the existing read-only Parquet view."""
    path = Path(parquet_path).expanduser()
    if not path.is_file():
        raise FileNotFoundError(f"Normalized FOCUS input not found: {path}. Run the existing Day 3 normalizer first.")
    from src.olap.analytics import DuckDBAnalytics

    with DuckDBAnalytics(path) as analytics:
        return {report: getattr(analytics, report)() for report in OLAP_REPORTS}


def load_dbt_marts(database_path: str | Path = DEFAULT_DBT_DATABASE) -> dict[str, list[dict[str, Any]]]:
    """Read the two existing dbt marts using DuckDB's read-only database mode."""
    path = Path(database_path).expanduser()
    if not path.is_file():
        raise FileNotFoundError(f"dbt database not found: {path}. Create it with the documented dbt build command.")
    import duckdb

    connection = duckdb.connect(str(path), read_only=True)
    try:
        available = {row[0] for row in connection.execute("SHOW TABLES").fetchall()}
        result: dict[str, list[dict[str, Any]]] = {}
        for key, table in DBT_TABLES.items():
            if table not in available:
                result[key] = []
                continue
            actual_columns = {row[0] for row in connection.execute(f'DESCRIBE "{table}"').fetchall()}
            missing = DBT_REQUIRED_COLUMNS[table] - actual_columns
            if missing:
                raise ValueError(f"dbt mart {table} is missing expected columns: {', '.join(sorted(missing))}")
            cursor = connection.execute(f'SELECT * FROM "{table}"')
            columns = [column[0] for column in cursor.description]
            result[key] = [dict(zip(columns, row)) for row in cursor.fetchall()]
        return result
    finally:
        connection.close()


def load_anomaly_report(report_path: str | Path) -> dict[str, Any]:
    """Load and minimally validate a previously generated anomaly JSON report."""
    path = Path(report_path).expanduser()
    if not path.is_file():
        raise FileNotFoundError(f"Anomaly report not found: {path}")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Could not read anomaly JSON report {path}: {exc}") from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("anomalies", []), list):
        raise ValueError("Anomaly report must be a JSON object with an 'anomalies' list.")
    if not all(isinstance(row, dict) for row in payload.get("anomalies", [])):
        raise ValueError("Anomaly report 'anomalies' entries must be JSON objects.")
    metadata = payload.get("run_metadata", {})
    if not isinstance(metadata, dict):
        raise ValueError("Anomaly report 'run_metadata' must be a JSON object when provided.")
    if not isinstance(payload.get("statuses", []), list):
        raise ValueError("Anomaly report 'statuses' must be a JSON list when provided.")
    if not all(isinstance(row, dict) for row in payload.get("statuses", [])):
        raise ValueError("Anomaly report 'statuses' entries must be JSON objects.")
    return payload


def _as_date(value: Any) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value[:10])
        except ValueError:
            return None
    return None


def filter_rows(
    rows: Iterable[dict[str, Any]],
    *,
    date_field: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    currency: str | Iterable[str] | None = None,
    provider: str | Iterable[str] | None = None,
    business_unit: str | Iterable[str] | None = None,
) -> list[dict[str, Any]]:
    """Filter only on fields present in each row; unsupported dimensions are ignored."""
    result = []

    def selected(value: Any, choices: str | Iterable[str] | None) -> bool:
        if choices is None or value is None or (not isinstance(choices, str) and len(choices) == 0):
            return True
        return value in choices if not isinstance(choices, str) else value == choices

    for row in rows:
        # Be defensive even when callers pass rows from an unvalidated optional report.
        if not isinstance(row, dict):
            continue
        currency_key = next((key for key in ("currency", "billing_currency", "BillingCurrency") if key in row), None)
        provider_key = next((key for key in ("provider", "Provider") if key in row), None)
        unit_key = next((key for key in ("business_unit", "BusinessUnit") if key in row), None)
        if currency_key is not None and not selected(row[currency_key], currency):
            continue
        if provider_key is not None and not selected(row[provider_key], provider):
            continue
        if unit_key is not None and not selected(row[unit_key], business_unit):
            continue
        if date_field and (start_date or end_date):
            row_date = _as_date(row.get(date_field))
            # Preserve unassignable dates so invalid-date quality records remain visible.
            if row_date is not None and ((start_date and row_date < start_date) or (end_date and row_date > end_date)):
                continue
        result.append(row)
    return result


def dimension_values(*row_groups: Iterable[dict[str, Any]], fields: tuple[str, ...]) -> list[str]:
    """Return sorted distinct non-empty values across heterogeneous row schemas."""
    values = set()
    for rows in row_groups:
        for row in rows:
            for field in fields:
                value = row.get(field)
                if value is not None and str(value).strip():
                    values.add(str(value))
    return sorted(values)


def date_bounds(*row_groups: Iterable[dict[str, Any]], fields: tuple[str, ...]) -> tuple[date, date] | None:
    values = [_as_date(row.get(field)) for rows in row_groups for row in rows for field in fields]
    dates = [value for value in values if value is not None]
    return (min(dates), max(dates)) if dates else None
