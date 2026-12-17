# FinOpsFlow dbt unit economics

This dbt-duckdb project reads the normalized FOCUS Parquet and daily telemetry Parquet as external sources. It does not write to either input. The documented commands run from the repository root, so the source paths are repository-root-relative. DuckDB resolves relative file references from the process working directory; override the paths with repository-root-relative values when needed. The profile database path is separately relative to `profiles.yml`.

From the repository root, after installing the already-declared `dbt-duckdb` dependency:

```powershell
python -m src.ingestion_focus.mock_telemetry_generator --start-date 2026-12-01 --days 30 --seed 42
dbt debug --project-dir dbt_finops --profiles-dir dbt_finops
dbt build --project-dir dbt_finops --profiles-dir dbt_finops --vars '{focus_parquet: data/processed/focus_normalized.parquet, telemetry_parquet: data/raw/daily_active_users_mock.parquet}'
```

Copy `profiles.example.yml` to `profiles.yml` before running; generated profile files and DuckDB artifacts should remain local. The mart is `daily_unit_economics`; `daily_cost_data_quality` reports unattributed source rows, unmatched cost or telemetry grains, and credits/adjustments excluded from positive usage cost. Cost is grouped by UTC `ChargePeriodStart` date, `BusinessUnit` tag, and billing currency. Premium users are telemetry rows with `UserTier = Premium`; tier rows describe disjoint user cohorts and sum to total active users.

Only nonnegative `Usage` charges contribute to `positive_usage_cost`. Purchase, Tax, Credit, Adjustment, and unsupported categories are reported as separate classifications and `effective_cost_amount` groups in `daily_cost_data_quality`; none are mixed into the usage numerator. The data-quality output assigns each source row one primary outcome (`processed`, `excluded`, or the relevant unmatched outcome), with separate classification, validation flags, source grain, and amount where applicable. Summing `record_count` across primary outcomes per `source_name` reconciles to that source's row count. `validation_flags` can contain multiple issues for one row and are secondary; do not sum them with primary outcomes. Costs with invalid/null dates, currencies, effective cost, missing/invalid attribution, or missing charge category are excluded with explicit reasons. Telemetry rows with invalid dates, business units, tiers, counts, or duplicate date/business-unit/tier grain are likewise excluded with explicit reasons. Null tags, invalid JSON, non-object JSON, absent/blank BusinessUnit, and non-string BusinessUnit values are excluded from attribution without assigning a fallback. Telemetry-only rows retain null currency because telemetry has no currency dimension. Unit-cost denominators of zero or missing remain null.

Outputs are synthetic examples when generated from the provided mocks. They do not measure actual business performance. Daily assignment uses the UTC calendar date of `ChargePeriodStart`; costs spanning multiple days are not prorated. The upstream Day 2 mocks lack some mandatory FOCUS fields, so this project does not claim full FOCUS certification.

## Read-Only Dashboard

From the repository root, prepare the normalized FOCUS and telemetry Parquet inputs, create the local `profiles.yml` from `profiles.example.yml` if needed, and build the dbt outputs explicitly:

```powershell
dbt build --project-dir dbt_finops --profiles-dir dbt_finops --vars '{focus_parquet: data/processed/focus_normalized.parquet, telemetry_parquet: data/raw/daily_active_users_mock.parquet}'
streamlit run dashboard/app.py
```

The app reads `daily_unit_economics` and `daily_cost_data_quality` from the dbt DuckDB database using a read-only connection. It reads normalized costs through the existing `DuckDBAnalytics` Parquet view, and optionally reads a previously written Day 5 anomaly JSON report. It never builds models, detects anomalies, or writes to these inputs. Streamlit `>=1.57,<2.0` is included in the root `requirements.txt`.

The unit-economics mart schema is date/business unit/currency and does not include provider. The quality mart does not include provider; telemetry quality rows do not have currency. The dashboard only applies filters when the relevant field exists. Cost displays retain currency as a dimension. Synthetic generator outputs are illustrative and must not be interpreted as production results.
