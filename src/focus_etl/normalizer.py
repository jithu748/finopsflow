"""Combined multi-cloud FOCUS 1.0 normalization pipeline and CLI."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
import sys
from typing import Any, Sequence

import pyarrow as pa
import pyarrow.parquet as pq

from src.focus_etl.aws_mapper import (
    map_aws_records_to_focus,
    validate_aws_source_columns,
)
from src.focus_etl.azure_mapper import (
    map_azure_records_to_focus,
    validate_azure_source_columns,
)
from src.focus_etl.normalization_utils import (
    MISSING_SOURCE_MANDATORY_FOCUS_COLUMNS,
    validate_focus_normalized_records,
    write_focus_parquet,
)

DEFAULT_AWS_INPUT = "data/raw/aws_cur_mock.parquet"
DEFAULT_AZURE_INPUT = "data/raw/azure_billing_mock.parquet"
DEFAULT_FOCUS_OUTPUT = "data/processed/focus_normalized.parquet"


@dataclass(frozen=True)
class NormalizationSummary:
    """Execution summary returned by the combined FOCUS normalization pipeline."""

    aws_rows: int
    azure_rows: int
    total_rows: int
    output_path: Path
    total_billed_cost: float
    total_effective_cost: float
    providers: tuple[str, ...]
    missing_mandatory_columns: tuple[str, ...]


def read_parquet_records(input_path: str | Path) -> tuple[list[str], list[dict[str, Any]]]:
    """Read a Parquet dataset and return its column names and row dictionaries."""
    path = Path(input_path)
    if not path.exists():
        raise FileNotFoundError(f"Input Parquet file not found: {path}")
    if not path.is_file():
        raise ValueError(f"Input path is not a file: {path}")

    table = pq.read_table(path)
    return list(table.column_names), table.to_pylist()


def normalize_aws_parquet(input_path: str | Path) -> list[dict[str, Any]]:
    """Read an AWS CUR Parquet file and normalize its rows to FOCUS 1.0."""
    columns, rows = read_parquet_records(input_path)
    missing = validate_aws_source_columns(columns)
    if missing:
        raise ValueError(
            f"AWS input {input_path} is missing required columns: {', '.join(missing)}"
        )
    return map_aws_records_to_focus(rows)


def normalize_azure_parquet(input_path: str | Path) -> list[dict[str, Any]]:
    """Read an Azure billing Parquet file and normalize its rows to FOCUS 1.0."""
    columns, rows = read_parquet_records(input_path)
    missing = validate_azure_source_columns(columns)
    if missing:
        raise ValueError(
            f"Azure input {input_path} is missing required columns: {', '.join(missing)}"
        )
    return map_azure_records_to_focus(rows)


def run_normalization_pipeline(
    aws_input: str | Path = DEFAULT_AWS_INPUT,
    azure_input: str | Path = DEFAULT_AZURE_INPUT,
    output_path: str | Path = DEFAULT_FOCUS_OUTPUT,
) -> NormalizationSummary:
    """Normalize AWS and Azure Parquet datasets, combine, validate, and export Parquet."""
    aws_normalized = normalize_aws_parquet(aws_input)
    azure_normalized = normalize_azure_parquet(azure_input)

    combined = [*aws_normalized, *azure_normalized]
    validate_focus_normalized_records(combined)

    written_path = write_focus_parquet(combined, output_path)
    total_billed = round(sum(row["BilledCost"] for row in combined), 6)
    total_effective = round(sum(row["EffectiveCost"] for row in combined), 6)
    providers = tuple(sorted({row["Provider"] for row in combined}))

    return NormalizationSummary(
        aws_rows=len(aws_normalized),
        azure_rows=len(azure_normalized),
        total_rows=len(combined),
        output_path=written_path,
        total_billed_cost=total_billed,
        total_effective_cost=total_effective,
        providers=providers,
        missing_mandatory_columns=MISSING_SOURCE_MANDATORY_FOCUS_COLUMNS,
    )


def build_cli_parser() -> argparse.ArgumentParser:
    """Create the CLI argument parser for the FOCUS 1.0 normalizer."""
    parser = argparse.ArgumentParser(
        description=(
            "Normalize AWS CUR and Azure billing Parquet exports into a combined "
            "FOCUS 1.0-aligned Parquet dataset."
        )
    )
    parser.add_argument(
        "--aws-input",
        type=str,
        default=DEFAULT_AWS_INPUT,
        help=f"Path to raw AWS CUR Parquet file (default: {DEFAULT_AWS_INPUT}).",
    )
    parser.add_argument(
        "--azure-input",
        type=str,
        default=DEFAULT_AZURE_INPUT,
        help=f"Path to raw Azure billing Parquet file (default: {DEFAULT_AZURE_INPUT}).",
    )
    parser.add_argument(
        "--output",
        type=str,
        default=DEFAULT_FOCUS_OUTPUT,
        help=f"Path for combined normalized Parquet output (default: {DEFAULT_FOCUS_OUTPUT}).",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint for normalizing AWS and Azure Parquet billing files."""
    parser = build_cli_parser()
    args = parser.parse_args(argv)

    try:
        summary = run_normalization_pipeline(
            aws_input=args.aws_input,
            azure_input=args.azure_input,
            output_path=args.output,
        )
    except (FileNotFoundError, ValueError, pa.ArrowInvalid, OSError) as exc:
        print(f"Normalization failed: {exc}", file=sys.stderr)
        return 1

    print(
        f"Normalized {summary.aws_rows} AWS rows + {summary.azure_rows} Azure rows "
        f"= {summary.total_rows} total rows -> {summary.output_path}\n"
        f"Providers: {', '.join(summary.providers) if summary.providers else 'none'} | "
        f"BilledCost=${summary.total_billed_cost:,.4f} | "
        f"EffectiveCost=${summary.total_effective_cost:,.4f}\n"
        f"Null mandatory FOCUS 1.0 columns (absent in raw inputs): "
        f"{', '.join(summary.missing_mandatory_columns)}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
