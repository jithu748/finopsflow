"""DuckDB OLAP engine for the Day 3 normalized FOCUS Parquet dataset."""

from __future__ import annotations

import argparse
from datetime import date, datetime
import json
from pathlib import Path
from typing import Any

import duckdb

from src.focus_etl.normalization_utils import FOCUS_1_0_COLUMNS
from src.olap import queries

DEFAULT_PARQUET_PATH = Path("data/processed/focus_normalized.parquet")
DEFAULT_DATABASE = ":memory:"
ANALYTICS_VIEW = "normalized_costs"
ANALYTICS_TIMEZONE = "UTC"


def _configure_utc_timezone(connection: duckdb.DuckDBPyConnection) -> None:
    """Use UTC calendar boundaries for timezone-aware FOCUS timestamps."""
    connection.execute(f"SET TimeZone = '{ANALYTICS_TIMEZONE}'")


def open_connection(database: str | Path = DEFAULT_DATABASE) -> duckdb.DuckDBPyConnection:
    """Open a DuckDB connection; in-memory mode avoids persistent artifacts by default."""
    connection = duckdb.connect(str(database))
    try:
        _configure_utc_timezone(connection)
    except Exception:
        connection.close()
        raise
    return connection


def _sql_string(value: str) -> str:
    """Quote a string literal for SQL when DuckDB cannot bind it in a view definition."""
    return "'" + value.replace("'", "''") + "'"


def create_analytics_view(
    connection: duckdb.DuckDBPyConnection,
    parquet_path: str | Path = DEFAULT_PARQUET_PATH,
    view_name: str = ANALYTICS_VIEW,
) -> None:
    """Validate the FOCUS columns and expose Parquet as a reusable DuckDB view."""
    _configure_utc_timezone(connection)
    path = Path(parquet_path).expanduser()
    if not path.exists():
        raise FileNotFoundError(f"Normalized Parquet input not found: {path}")
    if not path.is_file():
        raise ValueError(f"Normalized Parquet input is not a file: {path}")
    if (
        not view_name
        or not view_name.replace("_", "").isalnum()
        or view_name[0].isdigit()
    ):
        raise ValueError(f"Invalid SQL view name: {view_name!r}")

    resolved_path = path.resolve().as_posix()
    parquet_sql = _sql_string(resolved_path)
    source = connection.execute(f"SELECT * FROM read_parquet({parquet_sql}) LIMIT 0")
    actual_columns = [column[0] for column in source.description]
    missing = [column for column in FOCUS_1_0_COLUMNS if column not in actual_columns]
    if missing:
        raise ValueError(
            "Normalized Parquet is missing required FOCUS 1.0 columns: "
            + ", ".join(missing)
        )
    connection.execute(
        f"CREATE OR REPLACE VIEW {view_name} AS "
        f"SELECT * FROM read_parquet({parquet_sql})"
    )


def _rows(connection: duckdb.DuckDBPyConnection, sql: str) -> list[dict[str, Any]]:
    cursor = connection.execute(sql)
    names = [description[0] for description in cursor.description]
    return [dict(zip(names, row)) for row in cursor.fetchall()]


def _json_default(value: Any) -> str:
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    raise TypeError(f"Cannot serialize {type(value).__name__} to JSON")


class DuckDBAnalytics:
    """Connection-scoped analytics interface over one normalized Parquet dataset."""

    def __init__(
        self,
        parquet_path: str | Path = DEFAULT_PARQUET_PATH,
        database: str | Path = DEFAULT_DATABASE,
    ) -> None:
        self.parquet_path = Path(parquet_path)
        self.connection = open_connection(database)
        try:
            create_analytics_view(self.connection, self.parquet_path)
        except Exception:
            self.connection.close()
            raise

    def close(self) -> None:
        self.connection.close()

    def __enter__(self) -> "DuckDBAnalytics":
        return self

    def __exit__(self, exc_type: Any, exc: Any, traceback: Any) -> None:
        self.close()

    def query(self, sql: str) -> list[dict[str, Any]]:
        """Run a caller-supplied read query and return rows as dictionaries."""
        return _rows(self.connection, sql)

    def billed_by_provider(self) -> list[dict[str, Any]]:
        return _rows(self.connection, queries.TOTAL_BILLED_BY_PROVIDER)

    def effective_by_provider(self) -> list[dict[str, Any]]:
        return _rows(self.connection, queries.TOTAL_EFFECTIVE_BY_PROVIDER)

    def cost_by_service(self) -> list[dict[str, Any]]:
        return _rows(self.connection, queries.COST_BY_SERVICE)

    def daily_spending(self) -> list[dict[str, Any]]:
        return _rows(self.connection, queries.DAILY_SPENDING)

    def monthly_spending(self) -> list[dict[str, Any]]:
        return _rows(self.connection, queries.MONTHLY_SPENDING)

    def top_10_services(self) -> list[dict[str, Any]]:
        return _rows(self.connection, queries.TOP_10_SERVICES_BY_EFFECTIVE_COST)

    def provider_service_breakdown(self) -> list[dict[str, Any]]:
        return _rows(self.connection, queries.PROVIDER_SERVICE_BREAKDOWN)

    def billed_vs_effective(self) -> list[dict[str, Any]]:
        return _rows(self.connection, queries.BILLED_VS_EFFECTIVE)

    def currency_summary(self) -> list[dict[str, Any]]:
        return _rows(self.connection, queries.CURRENCY_SUMMARY)

    def data_quality_summary(self) -> dict[str, Any]:
        return _rows(self.connection, queries.DATA_QUALITY_SUMMARY)[0]

    def all_analytics(self) -> dict[str, Any]:
        """Return all documented reports; empty inputs produce empty lists and zero counts."""
        return {
            "billed_by_provider": self.billed_by_provider(),
            "effective_by_provider": self.effective_by_provider(),
            "cost_by_service": self.cost_by_service(),
            "daily_spending": self.daily_spending(),
            "monthly_spending": self.monthly_spending(),
            "top_10_services": self.top_10_services(),
            "provider_service_breakdown": self.provider_service_breakdown(),
            "billed_vs_effective": self.billed_vs_effective(),
            "currency_summary": self.currency_summary(),
            "data_quality": self.data_quality_summary(),
        }


def build_cli_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run DuckDB cost analytics over normalized FOCUS Parquet data."
    )
    parser.add_argument("--input", default=str(DEFAULT_PARQUET_PATH), help="Normalized Parquet path.")
    parser.add_argument(
        "--database",
        default=DEFAULT_DATABASE,
        help="DuckDB database path (default: in-memory).",
    )
    parser.add_argument("--indent", type=int, default=2, help="JSON indentation; use 0 for compact output.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_cli_parser().parse_args(argv)
    try:
        with DuckDBAnalytics(args.input, args.database) as analytics:
            print(json.dumps(analytics.all_analytics(), indent=args.indent or None, default=_json_default))
    except (FileNotFoundError, ValueError, duckdb.Error) as exc:
        print(f"Analytics error: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
