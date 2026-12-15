"""JSON-safe anomaly report construction and writing."""

from __future__ import annotations

from collections import Counter
from datetime import date, datetime
import json
from pathlib import Path
from typing import Any


def _json_default(value: Any) -> Any:
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    raise TypeError(f"Cannot serialize {type(value).__name__}")


def build_report(*, input_path: str, method: str, input_records: int,
                 processed_records: int, excluded: dict[str, int], anomalies: list[dict[str, Any]],
                 statuses: list[dict[str, Any]], config: dict[str, Any],
                 scored_records: int = 0, invalid_data: bool = False) -> dict[str, Any]:
    def counts(key: str) -> dict[str, int]:
        return dict(sorted(Counter(str(a.get(key, "unknown")) for a in anomalies).items()))
    return {"run_metadata": {"input_path": input_path, "detection_method": method, "config": config,
                             "mode": "report_only"},
            "record_counts": {"input_records": input_records, "processed_records": processed_records,
                              "excluded_records": sum(excluded.values())},
            "observation_counts": {
                "scored_daily_observations": scored_records,
                "insufficient_history_daily_observations": sum(
                    s.get("Status") == "insufficient_history" for s in statuses
                ),
            },
            "excluded_records": dict(excluded), "status": "invalid_data" if invalid_data else "complete",
            "insufficient_history_count": sum(s.get("Status") == "insufficient_history" for s in statuses),
            "statuses": statuses, "anomaly_counts": {"total": len(anomalies), "by_provider": counts("Provider"),
                "by_service": counts("ServiceName"), "by_currency": counts("BillingCurrency"),
                "by_severity": counts("Severity")}, "anomalies": anomalies}


def write_report(report: dict[str, Any], output_path: str | Path | None = None) -> str:
    serialized = json.dumps(report, indent=2, default=_json_default, allow_nan=False)
    if output_path:
        Path(output_path).write_text(serialized + "\n", encoding="utf-8")
    return serialized
