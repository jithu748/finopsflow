# FinOpsFlow demonstration runbook

Run commands from the repository root. The project uses synthetic billing and telemetry; outputs demonstrate pipeline behavior and are not production financial data.

## Prerequisites

- Python 3.11 is the version used by GitHub Actions.
- Install project dependencies with `python -m pip install -r requirements.txt`.
- Install dbt-duckdb through the requirements file. The CI dbt workflow additionally pins version 1.8.4.
- PowerShell examples below follow the repository's documented Windows setup. DuckDB may be blocked by Windows Application Control in some managed environments; see [environment and limitations](environment_and_limitations.md).

## 1. Set up the environment

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

## 2. Generate mock AWS and Azure billing

```powershell
python -m src.ingestion_focus.mock_aws_generator --rows 1000 --seed 42 --start-date 2026-12-01 --days 30
python -m src.ingestion_focus.mock_azure_generator --rows 1000 --seed 42 --start-date 2026-12-01 --days 30
```

Expected files: `data/raw/aws_cur_mock.parquet` and `data/raw/azure_billing_mock.parquet`. The generators print row counts, totals, and output paths. Both datasets are synthetic provider-style exports.

## 3. Normalize billing to the 43-column FOCUS-shaped schema

```powershell
python -m src.focus_etl.normalizer --aws-input data/raw/aws_cur_mock.parquet --azure-input data/raw/azure_billing_mock.parquet --output data/processed/focus_normalized.parquet
```

Expected output: `data/processed/focus_normalized.parquet`. The command prints the provider row counts and totals. Several source fields are unavailable and remain null; the output is not certified as fully FOCUS compliant.

## 4. Run DuckDB OLAP analytics

```powershell
python -m src.olap.analytics --input data/processed/focus_normalized.parquet
```

Expected output: a JSON analytics report on stdout. The default DuckDB database is in-memory, so this command does not create a database artifact. The report contains provider/service totals, trends, currency totals, and data-quality counts.

## 5. Run report-only anomaly detection

```powershell
python -m src.anomaly.detector --input data/processed/focus_normalized.parquet --method mad --min-history 7 --threshold 3.5 --min-absolute-impact 1 --min-percentage-impact 50 --output anomaly_report.json
```

Expected output: JSON on stdout and `anomaly_report.json` in the repository root. Candidates are reports for human review; this command does not send alerts. Synthetic histories do not validate real-world detection performance.

## 6. Generate daily active-user telemetry

```powershell
python -m src.ingestion_focus.mock_telemetry_generator --start-date 2026-12-01 --days 30 --seed 42 --output data/raw/daily_active_users_mock.parquet
```

Expected output: `data/raw/daily_active_users_mock.parquet`, containing synthetic usage-date, business-unit, tier, active-user, and API-call records.

## 7. Configure dbt and build/test unit economics

Create the local profile from the example. In PowerShell:

```powershell
Copy-Item dbt_finops/profiles.example.yml dbt_finops/profiles.yml
dbt debug --project-dir dbt_finops --profiles-dir dbt_finops
dbt build --project-dir dbt_finops --profiles-dir dbt_finops --vars '{focus_parquet: data/processed/focus_normalized.parquet, telemetry_parquet: data/raw/daily_active_users_mock.parquet}'
dbt test --project-dir dbt_finops --profiles-dir dbt_finops --vars '{focus_parquet: data/processed/focus_normalized.parquet, telemetry_parquet: data/raw/daily_active_users_mock.parquet}'
```

Expected database: `data/processed/finopsflow_units.duckdb` as set in `profiles.example.yml`. `dbt build` builds models and runs configured tests; the explicit `dbt test` command runs tests again. Main marts are `daily_unit_economics` and `daily_cost_data_quality`.

## 8. Launch the dashboard

```powershell
streamlit run dashboard/app.py
```

Open the local URL printed by Streamlit. The dashboard reads the normalized Parquet, existing dbt DuckDB database, and optional anomaly report. It does not generate data, run dbt, detect anomalies, or write these inputs. Adjust paths in the sidebar if using non-default locations.

## Troubleshooting

- **Input Parquet not found:** Run the relevant generator steps and normalizer from the repository root; check that commands completed and the expected files exist.
- **Normalization reports missing source columns:** Use the matching AWS/Azure mock generators from this repository, or supply provider files matching mapper source-column contracts.
- **dbt profile or connection error:** Confirm `dbt_finops/profiles.yml` exists, was copied from `profiles.example.yml`, and run `dbt debug` from the repository root.
- **dbt source file error:** Check the `focus_parquet` and `telemetry_parquet` vars and ensure both files exist. Paths in the documented commands are repository-root-relative.
- **Dashboard reports missing marts:** Complete `dbt build` first and verify the database path shown in the sidebar.
- **DuckDB native extension blocked on Windows:** A managed Windows Application Control policy can prevent DuckDB native extension loading. This is an environment restriction; the repository's CI validation uses Ubuntu 24.04. Use an approved environment where the extension can load.
- **No anomaly candidates:** A report can be valid with zero candidates. The detector requires sufficient prior history and applies score and impact gates; its output is report-only.
