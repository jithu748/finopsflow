"""Read-only Streamlit dashboard over existing FinOpsFlow outputs."""

from __future__ import annotations

from datetime import date
from pathlib import Path
import sys

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dashboard.data_access import (  # noqa: E402
    DEFAULT_DBT_DATABASE, DEFAULT_FOCUS_PARQUET, date_bounds, dimension_values,
    filter_rows, load_anomaly_report, load_dbt_marts, load_olap,
)

st.set_page_config(page_title="FinOpsFlow", page_icon="☁️", layout="wide")
st.title("FinOpsFlow | Cloud Cost Intelligence")
st.caption("Read-only dashboard. Generated mock billing and telemetry are synthetic examples, not production financial data.")

with st.sidebar:
    st.header("Inputs")
    focus_path = st.text_input("Normalized FOCUS Parquet", str(DEFAULT_FOCUS_PARQUET))
    dbt_path = st.text_input("dbt DuckDB database", str(DEFAULT_DBT_DATABASE))
    anomaly_path = st.text_input("Existing anomaly JSON (optional)", str(ROOT / "anomaly_report.json"))

try:
    olap = load_olap(focus_path)
except Exception as exc:
    olap = None
    st.warning(f"Cost analytics are unavailable: {exc}")

try:
    marts = load_dbt_marts(dbt_path)
except Exception as exc:
    marts = {"unit_economics": [], "data_quality": []}
    st.info(f"Unit economics and dbt quality marts are unavailable: {exc}")

anomaly_report = None
if anomaly_path.strip() and Path(anomaly_path).expanduser().exists():
    try:
        anomaly_report = load_anomaly_report(anomaly_path)
    except (FileNotFoundError, ValueError) as exc:
        st.warning(f"Optional anomaly report could not be loaded: {exc}")

olap = olap or {}
economics = marts["unit_economics"]
quality = marts["data_quality"]
anomalies = anomaly_report.get("anomalies", []) if anomaly_report else []
all_rows = [*olap.get("daily_spending", []), *economics, *quality, *anomalies]
bounds = date_bounds(all_rows, fields=("usage_date", "Date"))

with st.sidebar:
    currency_values = dimension_values(all_rows, fields=("currency", "billing_currency", "BillingCurrency"))
    provider_values = dimension_values(all_rows, fields=("provider", "Provider"))
    unit_values = dimension_values(all_rows, fields=("business_unit", "BusinessUnit"))
    selected_currencies = st.multiselect("Currency", currency_values, default=currency_values)
    selected_providers = st.multiselect("Provider", provider_values, default=provider_values)
    selected_units = st.multiselect("Business unit", unit_values, default=unit_values)
    if bounds:
        date_range = st.date_input("Date range", value=bounds, min_value=bounds[0], max_value=bounds[1])
        if isinstance(date_range, (tuple, list)) and len(date_range) == 2:
            start_date, end_date = date_range
        elif isinstance(date_range, date):
            start_date = end_date = date_range
        else:
            start_date = end_date = None
    else:
        start_date = end_date = None
        st.caption("Date filtering appears when an input contains valid dates.")


def apply_filters(rows, *, date_field=None, use_provider=True, use_unit=True):
    return filter_rows(
        rows,
        date_field=date_field,
        start_date=start_date,
        end_date=end_date,
        currency=selected_currencies or None,
        provider=(selected_providers or None) if use_provider else None,
        business_unit=(selected_units or None) if use_unit else None,
    )


tabs = st.tabs(["Overview", "Cost analytics", "Unit economics", "Data quality", "Anomalies"])

with tabs[0]:
    st.subheader("Executive overview")
    summary = apply_filters(olap.get("daily_spending", []), date_field="usage_date", use_provider=False, use_unit=False)
    currencies = sorted({r.get("currency") for r in summary if r.get("currency")})
    if not summary:
        st.info("No cost rows match the selected filters, or normalized FOCUS input is unavailable.")
    elif not currencies:
        st.info("Cost rows have no recognized currency value; no cross-currency total is calculated.")
    else:
        cols = st.columns(min(4, len(currencies)))
        for index, currency in enumerate(currencies):
            rows = [r for r in summary if r.get("currency") == currency]
            amount = sum(float(r["effective_cost"]) for r in rows if r.get("effective_cost") is not None)
            cols[index % len(cols)].metric(f"Effective spend ({currency})", f"{amount:,.2f}")
        st.dataframe(pd.DataFrame(summary), use_container_width=True, hide_index=True)
    provider = apply_filters(olap.get("effective_by_provider", []), use_unit=False)
    if provider:
        st.markdown("**Provider totals — ALL-TIME (kept separate by currency; date range does not apply)**")
        st.dataframe(pd.DataFrame(provider), use_container_width=True, hide_index=True)

with tabs[1]:
    st.subheader("Cost analytics")
    for title, key, date_key in (("Daily trend", "daily_spending", "usage_date"), ("Monthly trend", "monthly_spending", "usage_month")):
        st.markdown(f"**{title}**")
        if date_key == "usage_month":
            month_start = start_date.replace(day=1) if start_date else None
            month_end = end_date.replace(day=1) if end_date else None
            rows = filter_rows(olap.get(key, []), date_field=date_key, start_date=month_start, end_date=month_end, currency=selected_currencies or None)
        else:
            rows = apply_filters(olap.get(key, []), date_field=date_key, use_provider=False, use_unit=False)
        for currency in sorted({r.get("currency") for r in rows if r.get("currency")}):
            currency_rows = [r for r in rows if r.get("currency") == currency]
            frame = pd.DataFrame(currency_rows)
            if not frame.empty:
                frame[date_key] = pd.to_datetime(frame[date_key])
                st.caption(currency)
                st.line_chart(frame.set_index(date_key)[["billed_cost", "effective_cost"]])
        if rows:
            st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
        else:
            st.info(f"No {title.lower()} rows available for the selected filters.")
    for title, key in (("Provider breakdown", "provider_service_breakdown"), ("Service breakdown", "cost_by_service")):
        st.markdown(f"**{title}**")
        st.caption("The existing OLAP breakdown has no date column, so this table is not date-filtered.")
        rows = apply_filters(olap.get(key, []), use_unit=False)
        if rows:
            st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
        else:
            st.info("No breakdown rows available.")

with tabs[2]:
    st.subheader("Unit economics")
    st.caption("dbt mart grain: usage date, business unit, and billing currency. Provider is not present in this mart.")
    rows = apply_filters(economics, date_field="usage_date", use_provider=False)
    if rows:
        frame = pd.DataFrame(rows)
        st.dataframe(frame, use_container_width=True, hide_index=True)
        for currency in sorted({r.get("billing_currency") for r in rows if r.get("billing_currency")}):
            part = pd.DataFrame([r for r in rows if r.get("billing_currency") == currency])
            part["usage_date"] = pd.to_datetime(part["usage_date"])
            st.caption(f"Cost per user ({currency})")
            st.line_chart(part.set_index("usage_date")[["cost_per_active_user", "cost_per_premium_user"]])
    else:
        st.info("No unit-economics rows are available. Generate telemetry and run the documented dbt build.")

with tabs[3]:
    st.subheader("Data quality")
    st.caption("The dbt quality mart groups outcomes by source/date/business unit/currency (cost rows) and classification; provider is not in its schema.")
    rows = apply_filters(quality, date_field="usage_date", use_provider=False)
    if rows:
        frame = pd.DataFrame(rows)
        if "primary_status" in frame and "record_count" in frame:
            summary_frame = frame.groupby(["source_name", "primary_status"], dropna=False)["record_count"].sum().reset_index()
            st.dataframe(summary_frame, use_container_width=True, hide_index=True)
        st.dataframe(frame, use_container_width=True, hide_index=True)
    else:
        st.info("No dbt quality rows are available. Run the documented dbt build after preparing its inputs.")

with tabs[4]:
    st.subheader("Previously generated anomaly report")
    if anomaly_report is None:
        st.info("No anomaly JSON report was loaded. Generate one with the existing Day 5 CLI, then enter its path in the sidebar.")
    else:
        metadata = anomaly_report.get("run_metadata", {})
        st.caption(f"Report-only results · method: {metadata.get('detection_method', 'not provided')} · status: {anomaly_report.get('status', 'not provided')}")
        config = metadata.get("config")
        if isinstance(config, dict):
            st.json(config)
        rows = apply_filters(anomalies, date_field="Date", use_unit=False)
        if rows:
            st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
        else:
            st.info("No anomaly candidates match the selected filters.")
        statuses = anomaly_report.get("statuses", [])
        status_rows = apply_filters(statuses, date_field="Date", use_unit=False)
        if status_rows:
            st.markdown("**Observation statuses**")
            st.dataframe(pd.DataFrame(status_rows), use_container_width=True, hide_index=True)
