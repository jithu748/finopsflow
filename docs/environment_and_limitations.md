# Environment and limitations

## Validated GitHub Actions environment

- Both workflows run on Ubuntu 24.04 with Python 3.11.
- The main CI workflow installs `requirements.txt`, runs pytest, checks DuckDB native extension loading, and runs an OLAP analytics verification.
- The Day 6 dbt workflow installs `requirements.txt` and explicitly pins `dbt-duckdb==1.8.4`; it generates isolated synthetic inputs and runs `dbt debug`, `dbt build`, and `dbt test`.
- These workflow configurations and recorded run results do not establish that every operating system or every version admitted by the broad requirement ranges has been validated.

## Declared project dependencies

`requirements.txt` currently declares:

| Dependency | Requirement |
| --- | --- |
| pandas | `>=2.2.0` |
| pyarrow | `>=15.0.0` |
| duckdb | `>=1.1.0` |
| dbt-duckdb | `>=1.8.0` |
| scikit-learn | `>=1.5.0` |
| requests | `>=2.31.0` |
| pytest | `>=8.0.0` |
| streamlit | `>=1.57,<2.0` |

These are project dependency ranges, not exact versions evidenced by the stated CI records. The dbt workflow explicitly pins dbt-duckdb 1.8.4; the general CI workflow does not pin that adapter separately.

## Data and model limitations

- AWS/Azure billing and daily active-user telemetry are generated synthetic examples. They are not provider invoices, production usage, labeled anomaly data, or evidence of actual business performance.
- The raw billing mocks omit billing cycle dates, contracted rates, list prices, SKU identifiers, and availability zones. The normalized output follows the project's canonical 43-column schema, but several required, conditional, or recommended values remain null. The project does not claim full FOCUS certification.
- Costs assigned to unit economics use `EffectiveCost` and the UTC date of `ChargePeriodStart`; multi-day charge periods are not prorated. Currency remains separate. Only nonnegative `Usage` costs enter the positive usage-cost numerator.
- Synthetic histories cannot establish production anomaly accuracy, false-positive rates, seasonality, or ground truth.

## Operational boundaries

- Anomaly detection is report-only. It writes an optional JSON report and does not send webhook alerts or automatically remediate spend. Human review and threshold tuning are required before interpreting candidates operationally.
- The Streamlit dashboard reads existing analytics, dbt marts, and an optional anomaly report. It does not generate inputs, build dbt models, run anomaly detection, or write those sources.
- DuckDB native extension loading may be blocked on Windows systems governed by Application Control policy. This is an environment restriction, not a project feature or a validated Windows compatibility result. The documented GitHub Actions validation environment is Ubuntu 24.04.
