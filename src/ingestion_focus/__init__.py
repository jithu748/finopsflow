"""Mock cloud billing generators for AWS CUR and Azure billing exports."""

from __future__ import annotations

from importlib import import_module
from typing import Any

_EXPORT_MAP: dict[str, tuple[str, str]] = {
    "AWS_CUR_ARROW_SCHEMA": ("src.ingestion_focus.mock_aws_generator", "AWS_CUR_ARROW_SCHEMA"),
    "AWS_CUR_COLUMNS": ("src.ingestion_focus.mock_aws_generator", "AWS_CUR_COLUMNS"),
    "SUPPORTED_AWS_SERVICES": ("src.ingestion_focus.mock_aws_generator", "SUPPORTED_AWS_SERVICES"),
    "export_aws_records_to_parquet": (
        "src.ingestion_focus.mock_aws_generator",
        "export_aws_records_to_parquet",
    ),
    "generate_aws_billing_records": (
        "src.ingestion_focus.mock_aws_generator",
        "generate_aws_billing_records",
    ),
    "generate_aws_cur_parquet": (
        "src.ingestion_focus.mock_aws_generator",
        "generate_aws_cur_parquet",
    ),
    "validate_aws_columns": ("src.ingestion_focus.mock_aws_generator", "validate_aws_columns"),
    "validate_aws_record": ("src.ingestion_focus.mock_aws_generator", "validate_aws_record"),
    "validate_aws_records": ("src.ingestion_focus.mock_aws_generator", "validate_aws_records"),
    "AZURE_BILLING_ARROW_SCHEMA": (
        "src.ingestion_focus.mock_azure_generator",
        "AZURE_BILLING_ARROW_SCHEMA",
    ),
    "AZURE_BILLING_COLUMNS": ("src.ingestion_focus.mock_azure_generator", "AZURE_BILLING_COLUMNS"),
    "SUPPORTED_AZURE_METER_CATEGORIES": (
        "src.ingestion_focus.mock_azure_generator",
        "SUPPORTED_AZURE_METER_CATEGORIES",
    ),
    "export_azure_records_to_parquet": (
        "src.ingestion_focus.mock_azure_generator",
        "export_azure_records_to_parquet",
    ),
    "generate_azure_billing_parquet": (
        "src.ingestion_focus.mock_azure_generator",
        "generate_azure_billing_parquet",
    ),
    "generate_azure_billing_records": (
        "src.ingestion_focus.mock_azure_generator",
        "generate_azure_billing_records",
    ),
    "validate_azure_columns": (
        "src.ingestion_focus.mock_azure_generator",
        "validate_azure_columns",
    ),
    "validate_azure_record": (
        "src.ingestion_focus.mock_azure_generator",
        "validate_azure_record",
    ),
    "validate_azure_records": (
        "src.ingestion_focus.mock_azure_generator",
        "validate_azure_records",
    ),
}

__all__ = sorted(_EXPORT_MAP.keys())


def __getattr__(name: str) -> Any:
    """Lazily resolve package exports so `python -m` submodules emit no RuntimeWarning."""
    target = _EXPORT_MAP.get(name)
    if target is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    module_path, attr_name = target
    module = import_module(module_path)
    return getattr(module, attr_name)
