"""Anomaly detection orchestration and report-only CLI."""

from __future__ import annotations

import argparse
from datetime import date
import json
from pathlib import Path
from typing import Any

from src.anomaly.features import prepare_daily_series
from src.anomaly.isolation_forest import score_isolation_forest
from src.anomaly.reporting import build_report, write_report
from src.anomaly.statistical import StatisticalConfig, score_statistical
DEFAULT_PARQUET_PATH = Path("data/processed/focus_normalized.parquet")


def _charge_category_exclusions(rows: list[dict[str, Any]]) -> dict[str, int]:
    """Count credit/adjustment lines separately, including rows with bad dates."""
    result = {"credit_records": 0, "adjustment_records": 0}
    for row in rows:
        category = row.get("ChargeCategory")
        count = int(row.get("InputRecordCount", 1))
        if category == "Credit":
            result["credit_records"] += count
        elif category == "Adjustment":
            result["adjustment_records"] += count
    return result


class AnomalyConfig(StatisticalConfig):
    pass


def detect_records(rows: list[dict[str, Any]], *, config: AnomalyConfig | None = None,
                   method: str = "mad", group_by: tuple[str, ...] = (), input_path: str = "<memory>") -> dict[str, Any]:
    config = config or AnomalyConfig()
    if config.min_history < 1 or config.window < 1 or config.threshold <= 0:
        raise ValueError("min_history/window must be positive and threshold must be > 0")
    daily, excluded, input_count = prepare_daily_series(rows, group_by=group_by)
    # Credit and adjustment rows are counted as excluded by feature preparation.
    positive = daily
    if method in {"mad", "iqr"}:
        anomalies, statuses = score_statistical(positive, config, method)
    elif method == "isolation_forest":
        anomalies, statuses = score_isolation_forest(positive, config)
    elif method == "all":
        mad_results, statuses = score_statistical(positive, config, "mad")
        iqr_results, iqr_statuses = score_statistical(positive, config, "iqr")
        anomalies = mad_results + iqr_results
        status_map = {(tuple((k, v) for k, v in item.items() if k != "Reason")): item
                      for item in statuses + iqr_statuses}
        statuses = list(status_map.values())
    else:
        raise ValueError("method must be mad, iqr, isolation_forest, or all")
    insufficient = sum(status.get("Status") == "insufficient_history" for status in statuses)
    report = build_report(input_path=input_path, method=method, input_records=input_count,
                        processed_records=sum(row["RecordCount"] for row in daily), excluded=excluded,
                        anomalies=anomalies, statuses=statuses,
                        scored_records=max(0, len(daily) - insufficient),
                        config={**config.__dict__, "group_by": list(group_by)},
                        invalid_data=any(excluded[key] for key in (
                            "missing_charge_period_start", "missing_cost", "invalid_cost", "missing_group_identifier")))
    report["charge_category_exclusions"] = _charge_category_exclusions(rows)
    return report


class AnomalyDetector:
    def __init__(self, parquet_path: str | Path = DEFAULT_PARQUET_PATH,
                 config: AnomalyConfig | None = None, group_by: tuple[str, ...] = ()) -> None:
        self.parquet_path = Path(parquet_path)
        self.config = config or AnomalyConfig()
        self.group_by = group_by

    def run(self, *, method: str = "mad", start_date: date | None = None,
            end_date: date | None = None) -> dict[str, Any]:
        if start_date is not None and end_date is not None and start_date > end_date:
            raise ValueError("start_date must be on or before end_date")
        from src.anomaly.queries import daily_cost_sql
        from src.olap.analytics import DuckDBAnalytics
        # Use existing context-managed DuckDB API and its validated FOCUS 1.0 view.
        with DuckDBAnalytics(self.parquet_path) as analytics:
            rows = analytics.query(daily_cost_sql(self.group_by))
        # Retain all pre-start observations for warm-up, and discard dates after
        # end_date so they cannot enter any baseline or model fit.
        source_rows = rows
        rows = [r for r in source_rows if r["Date"] is None or end_date is None or r["Date"] <= end_date]
        prepared = []
        for row in rows:
            prepared.append({"Provider": row["Provider"], "ServiceName": row["ServiceName"],
                "BillingCurrency": row["BillingCurrency"], "ChargePeriodStart": row["Date"], "Cost": row["Cost"],
                "ChargeCategory": row["ChargeCategory"],
                "InputRecordCount": row["InputRecordCount"],
                "CostRecordCount": row["CostRecordCount"],
                **({"SubAccountId": row["SubAccountId"]} if "SubAccountId" in row else {}),
                **({"RegionId": row["RegionId"]} if "RegionId" in row else {})})
        report = detect_records(prepared, config=self.config, method=method,
                                group_by=self.group_by, input_path=str(self.parquet_path))
        def in_output_range(day: date | None) -> bool:
            if day is None:
                # An unassignable date remains visible as an input exclusion
                # under any requested range, never as a scored observation.
                return True
            return ((start_date is None or day >= start_date)
                    and (end_date is None or day <= end_date))

        report["anomalies"] = [a for a in report["anomalies"] if in_output_range(a["Date"])]
        report["statuses"] = [s for s in report["statuses"] if in_output_range(s["Date"])]
        # Summarize the requested output interval separately from warm-up history.
        output_rows = [row for row in prepared if in_output_range(row["ChargePeriodStart"])]
        output_daily, output_excluded, output_input_count = prepare_daily_series(
            output_rows, group_by=self.group_by
        )
        output_insufficient = sum(s.get("Status") == "insufficient_history" for s in report["statuses"])
        report["record_counts"] = {
            "input_records": output_input_count,
            "processed_records": sum(row["RecordCount"] for row in output_daily),
            "excluded_records": sum(output_excluded.values()),
        }
        report["observation_counts"] = {
            "scored_daily_observations": max(0, len(output_daily) - output_insufficient),
            "insufficient_history_daily_observations": output_insufficient,
        }
        warmup_input_count = sum(
            int(row["InputRecordCount"]) for row in prepared
            if start_date is not None and row["ChargePeriodStart"] is not None
            and row["ChargePeriodStart"] < start_date
        )
        outside_date_range_count = sum(
            int(row["InputRecordCount"]) for row in source_rows
            if end_date is not None and row["Date"] is not None and row["Date"] > end_date
        )
        source_record_count = sum(int(row["InputRecordCount"]) for row in source_rows)
        missing_timestamp_count = sum(
            int(row["InputRecordCount"]) for row in source_rows if row["Date"] is None
        )
        report["run_metadata"].update({"start_date": start_date.isoformat() if start_date else None,
                                       "end_date": end_date.isoformat() if end_date else None,
                                       "warmup_input_records": warmup_input_count,
                                       "outside_date_range_records": outside_date_range_count,
                                       "source_records_read": source_record_count,
                                       "missing_charge_period_start_records": missing_timestamp_count,
                                       "observed_day_windows": True})
        report["excluded_records"] = output_excluded
        report["charge_category_exclusions"] = _charge_category_exclusions(output_rows)
        report["insufficient_history_count"] = output_insufficient
        report["anomaly_counts"] = _refresh_anomaly_counts(report["anomalies"])
        report["status"] = "invalid_data" if any(output_excluded[key] for key in (
            "missing_charge_period_start", "missing_cost", "invalid_cost", "missing_group_identifier")) else "complete"
        return report


def _refresh_anomaly_counts(anomalies: list[dict[str, Any]]) -> dict[str, Any]:
    from collections import Counter
    def group_counts(key: str) -> dict[str, int]:
        return dict(sorted(Counter(str(item.get(key, "unknown")) for item in anomalies).items()))
    return {"total": len(anomalies), "by_provider": group_counts("Provider"),
            "by_service": group_counts("ServiceName"), "by_currency": group_counts("BillingCurrency"),
            "by_severity": group_counts("Severity")}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Detect cost anomalies from normalized FOCUS Parquet (report only).")
    parser.add_argument("--input", default=str(DEFAULT_PARQUET_PATH))
    parser.add_argument("--method", choices=("mad", "iqr", "isolation_forest", "all"), default="mad")
    parser.add_argument("--min-history", type=int, default=7)
    parser.add_argument("--window", type=int, default=30)
    parser.add_argument("--threshold", type=float, default=3.5)
    parser.add_argument("--min-absolute-impact", type=float, default=1.0)
    parser.add_argument("--min-percentage-impact", type=float, default=50.0)
    parser.add_argument("--group-account", action="store_true")
    parser.add_argument("--group-region", action="store_true")
    parser.add_argument("--start-date", type=date.fromisoformat)
    parser.add_argument("--end-date", type=date.fromisoformat)
    parser.add_argument("--output", help="Optional JSON report path; stdout remains available.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    config = AnomalyConfig(min_history=args.min_history, window=args.window, threshold=args.threshold,
        min_absolute_impact=args.min_absolute_impact, min_percentage_impact=args.min_percentage_impact)
    groups = tuple(name for name, enabled in (("account", args.group_account), ("region", args.group_region)) if enabled)
    try:
        report = AnomalyDetector(args.input, config, groups).run(method=args.method,
            start_date=args.start_date, end_date=args.end_date)
        print(write_report(report, args.output))
    except (FileNotFoundError, ValueError, RuntimeError) as exc:
        print(json.dumps({"status": "invalid_data", "error": str(exc)}))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
