# FinOpsFlow: Cloud Cost Intelligence & Unit Economics Engine

An end-to-end FinOps analytics pipeline that ingests disparate multi-cloud billing data (AWS Cost & Usage Reports and Azure billing exports), normalizes them into the open-source **FinOps Foundation FOCUS 1.0** schema, queries millions of rows in sub-second latency with **DuckDB**, computes unit economics (**Cost per Active/Premium User**) using **dbt**, detects unexpected cost spikes with **Isolation Forest**, and visualizes spend allocation through Sankey and waterfall charts.

## Architecture

```text
[Mock AWS CUR & Azure Billing] ──► [FOCUS 1.0 ETL (Python / PyArrow)]
                                              │
                                              ▼
[Daily Active Users Telemetry] ──► [DuckDB OLAP + dbt Unit Economics]
                                              │
                     ┌────────────────────────┴────────────────────────┐
                     ▼                                                 ▼
      [Isolation Forest Anomaly Detector]                 [Financial Dashboard UI]
          (Webhook Alert on Spikes)                      (Sankey & Waterfall Charts)
```

## Project Structure

```text
finopsflow/
├── README.md
├── requirements.txt
├── .gitignore
├── docs/
│   └── schema_contract.md
├── src/
│   ├── ingestion_focus/   # Mock AWS CUR & Azure provider billing generators
│   ├── generators/        # Mock AWS CUR, Azure billing, and DAU data generators
│   ├── focus_etl/         # FOCUS 1.0 schema definitions, mappers, and validators
│   ├── olap/              # DuckDB loader and 10M-row performance benchmarks
│   └── anomaly/           # Isolation Forest cost-spike detector and webhook alerts
├── dbt_finops/            # dbt models for aggregations and unit economics joins
├── dashboard/             # Financial dashboard & Sankey / waterfall visualizations
└── tests/                 # Unit and schema audit tests
```

## Quick Start

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m unittest discover -s tests -v
```

## Generating Mock Provider Billing Datasets (Day 2)

Generate synthetic, reproducible AWS CUR and Azure billing Parquet datasets under `data/raw/` (excluded from Git via `.gitignore`):

```powershell
# Generate 1,000 synthetic AWS CUR records (EC2, S3, RDS, Lambda)
python -m src.ingestion_focus.mock_aws_generator --rows 1000

# Generate 1,000 synthetic Azure billing records (Virtual Machines, Storage, SQL Database, Virtual Network)
python -m src.ingestion_focus.mock_azure_generator --rows 1000
```

Optional CLI flags supported by both generators:
- `--rows`: Number of billing line items to generate (default: `1000`)
- `--seed`: Random seed for reproducible generation (default: `42`)
- `--output`: Output Parquet path (defaults: `data/raw/aws_cur_mock.parquet` and `data/raw/azure_billing_mock.parquet`)
- `--start-date`: UTC start date in `YYYY-MM-DD` or ISO-8601 format (default: `2026-12-01`)
- `--days`: Number of days in the usage window (default: `30`)

> Note: These datasets are synthetic mock exports in provider-native column formats for local development and testing. They are not real cloud-provider billing data and are not FOCUS 1.0 normalized prior to ETL mapping.
