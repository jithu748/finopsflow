# FinOpsFlow Final Presentation Outline

- **Project**: FinOpsFlow: Cloud Cost Intelligence & Unit Economics Engine
- **Baseline revision**: `d6616a606d248fec2b3ff80c3a9ae55b705e44d4`
- **Important scope note**: All billing and telemetry inputs in the repository are **synthetic mock examples**. Verification metrics validate software pipeline behavior only and do not establish production anomaly accuracy, actual cloud cost savings, or full FOCUS 1.0 certification.

---

## Slide 1: Project Introduction — FinOpsFlow

- **Slide Title**: FinOpsFlow: Multi-Cloud Cost Intelligence & Unit Economics Engine
- **Key Bullet Points**:
  - End-to-end Python, PyArrow, DuckDB, dbt, and Streamlit analytics pipeline for multi-cloud FinOps.
  - Ingests **synthetic** AWS Cost & Usage Report (CUR) and Microsoft Azure billing exports alongside **synthetic** daily active-user telemetry.
  - Normalizes provider-specific exports into a unified 43-column FOCUS 1.0–shaped Parquet dataset (`data/processed/focus_normalized.parquet`).
  - Delivers in-process SQL OLAP reporting, report-only anomaly detection, unit-economics and data-quality dbt marts, and a read-only Streamlit dashboard.
- **Technical Explanation**:
  - Modular architecture separated under `src/ingestion_focus/`, `src/focus_etl/`, `src/olap/`, `src/anomaly/`, `dbt_finops/`, and `dashboard/`, with automated CI workflows running on Ubuntu 24.04 / Python 3.11.
  - Designed to demonstrate transparent FinOps data engineering contracts without fabricating unavailable provider fields or claiming measured production savings.
- **Suggested Visual or Architecture Diagram**:
  - Title banner paired with a 5-stage horizontal pipeline strip: `Synthetic Ingestion -> FOCUS ETL -> DuckDB OLAP -> Anomaly & dbt Marts -> Read-Only Streamlit UI`.
- **Speaker Notes**:
  - Introduce FinOpsFlow as a multi-cloud FinOps data engineering pipeline. State clearly at the outset that all datasets used in the project are synthetically generated to validate schema contracts, data quality reconciliation, and analytics workflows—not real cloud invoices or production cost reductions.

---

## Slide 2: Problem Statement & Engineering Goals

- **Slide Title**: Why Multi-Cloud FinOps Needs Standardized Schemas & Transparent Quality Gates
- **Key Bullet Points**:
  - **Schema fragmentation**: AWS CUR (`lineItem/UnblendedCost`, `product/ProductName`, `resourceTags/user:*`) and Azure exports (`CostInBillingCurrency`, `MeterCategory`, JSON `Tags`) use incompatible column names, resource identifiers, and discount structures.
  - **Silent data corruption risk**: Replacing missing costs with `0`, blending currencies, or hiding unattributed tags silently skews unit economics and anomaly baselines.
  - **Disconnected spend & usage telemetry**: Infrastructure spend lacks product context until joined safely to daily active-user cohorts (`Cost per Active User` and `Cost per Premium User`).
- **Technical Explanation**:
  - FinOpsFlow keeps **BilledCost** (invoiced/unblended charge) distinct from **EffectiveCost** (amortized post-commitment cost), preserves `BillingCurrency` across every aggregation, and surfaces missing or malformed records explicitly in data-quality outputs.
- **Suggested Visual or Architecture Diagram**:
  - Two-column comparison diagram mapping raw AWS CUR and raw Azure columns into standardized FOCUS 1.0 columns, paired with a callout box: `No Silent Zeroes | Currency Isolation | Explicit Nulls`.
- **Speaker Notes**:
  - Explain that FinOps pipelines lose stakeholder trust when they mask missing tags as defaults or mix currencies. FinOpsFlow makes every exclusion and null boundary explicit from ingestion through marts.

---

## Slide 3: End-to-End Architecture & Workflow

- **Slide Title**: FinOpsFlow End-to-End Architecture & Execution Flow
- **Key Bullet Points**:
  - **Parquet backbone**: Snappy-compressed PyArrow Parquet artifacts stored under `data/raw/` and `data/processed/` (excluded from Git via `.gitignore`).
  - **Strict read-only separation**: `src/olap/`, `src/anomaly/`, `dbt_finops/`, and `dashboard/app.py` never rewrite upstream Parquet inputs.
  - **Reproducible CLI workflow**: Every stage executes independently via documented commands in `docs/demo_runbook.md`.
- **Technical Explanation**:
  - Upstream synthetic generators (`mock_aws_generator.py`, `mock_azure_generator.py`, `mock_telemetry_generator.py`) feed the FOCUS normalizer (`normalizer.py`), producing `data/processed/focus_normalized.parquet`.
  - DuckDB powers both an in-memory `normalized_costs` SQL view (`src/olap/analytics.py`) and the persistent `dbt-duckdb` warehouse (`data/processed/finopsflow_units.duckdb`).
- **Suggested Visual or Architecture Diagram**:
  ```text
  [Synthetic AWS CUR & Azure Billing] ──► [FOCUS 1.0 ETL (PyArrow)] ──► focus_normalized.parquet
                                                                                  │
  [Synthetic Daily Active Users] ─────────────────────┐                           ├──► [DuckDB OLAP View]
                                                      ▼                           │         │
                                           [dbt-duckdb Marts] ◄───────────────────┘         ▼
                                       (finopsflow_units.duckdb)                  [Anomaly Detector]
                                                      │                           (Report-only JSON)
                                                      └──────────► [Read-Only Streamlit UI] ◄───────┘
  ```
- **Speaker Notes**:
  - Walk through the DAG from ingestion to dashboard. Emphasize the operational boundary: the Streamlit UI is strictly read-only and never triggers dbt builds or anomaly detection runs.

---

## Slide 4: Synthetic AWS & Azure Ingestion

- **Slide Title**: Reproducible Synthetic Cloud Billing & Telemetry Generators
- **Key Bullet Points**:
  - **AWS CUR mock** (`src/ingestion_focus/mock_aws_generator.py`): 21 CUR-style columns simulating `AmazonEC2`, `AmazonS3`, `AmazonRDS`, and `AWSLambda` across `us-east-1`, `us-west-2`, `eu-west-1`, and `ap-south-1`.
  - **Azure Billing mock** (`src/ingestion_focus/mock_azure_generator.py`): 21 Azure-style columns simulating `Virtual Machines`, `Storage`, `SQL Database`, and `Virtual Network` across `eastus`, `westus2`, `westeurope`, and `centralindia`.
  - **Telemetry mock** (`src/ingestion_focus/mock_telemetry_generator.py`): Disjoint `Free` (72%), `Standard` (23%), and `Premium` (5%) user cohorts per `BusinessUnit` (`CoreApp`, `DataPlatform`, `MLOps`).
  - **Deterministic & validated**: Uses isolated `random.Random(seed)` (`--seed 42`), UTC timestamps (`timestamp[us, tz=+00:00]`), schema validation, and PyArrow Parquet export.
- **Technical Explanation**:
  - Default 30-day runs (`--start-date 2026-12-01 --days 30`) generate `1,000` synthetic AWS rows, `1,000` synthetic Azure rows, and `270` synthetic telemetry rows (`30` days x `3` business units x `3` tiers), including simulated commitment discounts and occasional ~3% usage spikes.
- **Suggested Visual or Architecture Diagram**:
  - Three-card generator summary displaying CLI commands, simulated services/tiers, and verified synthetic row counts (`1,000` AWS, `1,000` Azure, `270` Telemetry).
- **Speaker Notes**:
  - Clarify that these outputs are synthetic mock exports designed to test downstream ETL, SQL, and UI contracts—not real vendor invoices—while preserving realistic structures such as AWS ARNs, Azure ARM paths, and amortized commitment rates.

---

## Slide 5: FOCUS 1.0 Normalization Engine

- **Slide Title**: Multi-Cloud Standardization into the 43-Column FOCUS 1.0 Schema
- **Key Bullet Points**:
  - Implemented in `src/focus_etl/` (`normalization_utils.py`, `aws_mapper.py`, `azure_mapper.py`, `normalizer.py`).
  - Uses exact 43-column FOCUS 1.0 names (`Provider`, `Publisher`, `InvoiceIssuer`, `BilledCost`, `EffectiveCost`, `ChargePeriodStart`, `ChargePeriodEnd`, `Tags`, etc.).
  - Preserves provider cost semantics: AWS `lineItem/UnblendedCost` -> `BilledCost` and `lineItem/NetAmortizedCost` -> `EffectiveCost`; Azure `CostInBillingCurrency` -> `BilledCost` and `AmortizedCost` -> `EffectiveCost`.
  - Parses AWS ARNs and nested Azure ARM IDs (including `Microsoft.Sql/servers/databases`), serializes `Tags` to canonical JSON objects, and retains negative `Credit` and `Adjustment` values while rejecting missing costs.
- **Technical Explanation**:
  - Produces `2,000` combined rows (`43` columns) in `data/processed/focus_normalized.parquet`.
  - **Honest compliance boundary**: Because the Day 2 raw mocks omit monthly cycle dates, contracted rates, list prices, SKU IDs, and availability zones, mandatory fields `BillingPeriodStart`, `BillingPeriodEnd`, `ContractedCost`, and `ListCost` remain `null` rather than fabricated; full FOCUS certification is **not** claimed.
- **Suggested Visual or Architecture Diagram**:
  - Schema alignment diagram showing AWS (21 columns) + Azure (21 columns) -> `FOCUS_1_0_ARROW_SCHEMA` (43 columns), highlighting populated fields vs. documented null fields.
- **Speaker Notes**:
  - Emphasize that `aws_mapper.py` and `azure_mapper.py` preserve true cost semantics, never silently substitute zero for missing costs, and transparently leave unavailable FOCUS fields null.

---

## Slide 6: DuckDB OLAP Analytics Engine

- **Slide Title**: In-Process SQL Analytics Directly Over Parquet with DuckDB
- **Key Bullet Points**:
  - Implemented in `src/olap/analytics.py` and `src/olap/queries.py` against the 43-column `FOCUS_1_0_COLUMNS` contract.
  - Creates an in-memory `normalized_costs` view directly over `focus_normalized.parquet` without duplicating or rewriting data.
  - Enforces UTC session timezone (`SET TimeZone = 'UTC'`) and explicit UTC date/month bucketing (`timezone('UTC', ChargePeriodStart)`).
  - Outputs JSON reports covering provider/service aggregations, `billed_vs_effective`, top-10 services, daily (`30` rows) and monthly trends, currency summaries, and data-quality counts.
- **Technical Explanation**:
  - `DuckDBAnalytics` validates all 43 FOCUS columns when creating the view, handles empty inputs cleanly, and keeps `BillingCurrency` separate in every `GROUP BY`.
- **Suggested Visual or Architecture Diagram**:
  - Query flow diagram: `focus_normalized.parquet` -> `DuckDBAnalytics` (`UTC` view `normalized_costs`) -> 10 reusable SQL queries (`queries.py`) -> JSON analytics output.
- **Speaker Notes**:
  - Highlight why DuckDB is effective here: zero-copy querying over Parquet, strict UTC calendar boundaries independent of host timezone, and built-in data-quality observability.

---

## Slide 7: Report-Only Cloud Cost Anomaly Detection

- **Slide Title**: Prior-Only Statistical & Point-in-Time Anomaly Detection
- **Key Bullet Points**:
  - Implemented in `src/anomaly/` (`detector.py`, `features.py`, `statistical.py`, `isolation_forest.py`, `reporting.py`).
  - **No future data leakage**: Rolling **MAD** (default) and **IQR** baselines compute medians and spread exclusively from prior observations per `(Provider, ServiceName, BillingCurrency, ChargeCategory)` cohort (with optional `SubAccountId`/`RegionId` grouping).
  - **Optional Isolation Forest** (`random_state=42`): Fits per scored date using only earlier log-cost and prior-relative-change vectors, calibrated on prior training scores.
  - **Explicit exclusions & gates**: Credits, adjustments, missing timestamps, and missing costs are excluded and reconciled separately; candidates require both score (`threshold=3.5`) and impact (`min_absolute_impact=1.0`, `min_percentage_impact=50.0`) gates.
- **Technical Explanation**:
  - In the Day 20 local Codespaces validation (`--method mad --min-history 7`), the detector completed (`status: complete`) with **4 report-only candidates**. Detection is strictly **report-only** (no webhook alerts or automated remediation), and synthetic histories do not establish production precision or false-positive rates.
- **Suggested Visual or Architecture Diagram**:
  - Rolling window schematic: `Prior History (t-w .. t-1)` -> `MAD / IQR / Isolation Forest Baseline` -> `Current Day (t)` -> `Score & Impact Gates` -> `Report-Only JSON (anomalies, statuses, exclusions)`.
- **Speaker Notes**:
  - Explain the two core design safeguards: strict point-in-time separation so future spend never shifts past baselines, and explicit `insufficient_history` statuses rather than firing false alarms on short series.

---

## Slide 8: dbt Unit Economics & Data Quality Marts

- **Slide Title**: Unit Economics & Row-Level Data Quality Reconciliation in dbt
- **Key Bullet Points**:
  - `dbt_finops/` reads `focus_normalized.parquet` and `daily_active_users_mock.parquet` as external DuckDB sources and materializes `data/processed/finopsflow_units.duckdb`.
  - **Staging quality gates** (`stg_focus_costs.sql`, `stg_telemetry.sql`): Validate UTC dates, 3-letter ISO currency codes, finite nonnegative `Usage` costs, JSON object `Tags` with a non-empty string `BusinessUnit`, and unique telemetry grain.
  - **Two core marts**:
    - `daily_unit_economics` (`90` rows in Day 20 run): Computes `cost_per_active_user` and `cost_per_premium_user` at `(usage_date, business_unit, billing_currency)` grain, returning `null` for zero or missing denominators.
    - `daily_cost_data_quality` (`360` rows in Day 20 run): Assigns every source row an exclusive `primary_status` (`processed`, `excluded`, `unmatched_cost`, `unmatched_telemetry`) reconciling 100% of input rows, alongside separate non-additive `validation_flags`.
- **Technical Explanation**:
  - Only nonnegative `Usage` rows enter `positive_usage_cost`; `Purchase`, `Tax`, `Credit`, `Adjustment`, and `Other` categories are tracked separately. Verified via `dbt build` (`35` total results, `0` errors: `6` models, `18` data tests, `11` unit tests including 7 explicit SQL source fixtures).
- **Suggested Visual or Architecture Diagram**:
  - dbt lineage DAG: `sources (focus_costs, daily_active_users)` -> `stg_focus_costs & stg_telemetry` -> `int_daily_cost_by_business_unit & int_daily_telemetry_by_business_unit` -> `daily_unit_economics (90 rows)` & `daily_cost_data_quality (360 rows)`.
- **Speaker Notes**:
  - Emphasize row-level auditability: every input row from both billing and telemetry is reconciled in `daily_cost_data_quality`, and invalid `BusinessUnit` tags or duplicate telemetry grains are flagged without silent fallbacks.

---

## Slide 9: Read-Only Streamlit Dashboard

- **Slide Title**: Interactive Read-Only FinOps Dashboard (`dashboard/app.py`)
- **Key Bullet Points**:
  - Built with Streamlit (`>=1.57,<2.0`) and Pandas (`dashboard/app.py`, `dashboard/data_access.py`).
  - **Five analytical tabs**: `Overview`, `Cost analytics`, `Unit economics`, `Data quality`, and `Anomalies`.
  - **Strictly read-only**: Connects to `finopsflow_units.duckdb` with `read_only=True`, queries `focus_normalized.parquet` via `DuckDBAnalytics`, and optionally loads `anomaly_report.json` without triggering builds or writes.
  - **Schema-aware filtering**: Sidebar filters (`Currency`, `Provider`, `Business unit`, `Date range`) apply only where each mart or report supports that dimension, keeping currencies strictly separated.
- **Technical Explanation**:
  - Verified in Day 20 Codespaces validation: Streamlit `AppTest` rendered all five sections without exceptions or missing-data messages, and the live Streamlit health endpoint returned `HTTP 200`. Missing inputs surface actionable setup instructions rather than tracebacks.
- **Suggested Visual or Architecture Diagram**:
  - Dashboard wireframe showing the Sidebar (`Inputs + Dimension/Date Filters`) on the left and the 5 tabs (`Overview | Cost analytics | Unit economics | Data quality | Anomalies`) mapped to their read-only data sources.
- **Speaker Notes**:
  - Note how the UI respects schema boundaries—for example, clearly labeling that `daily_unit_economics` has no provider column and never summing metrics across different billing currencies.

---

## Slide 10: Testing, Results, Limitations & Future Scope

- **Slide Title**: Verification Evidence, Known Limitations & Next Steps
- **Key Bullet Points**:
  - **GitHub Actions CI (Ubuntu 24.04 / Python 3.11)** per `docs/verification_evidence.md`:
    - Commit `dc10313`: `FinOpsFlow CI` (`50351705173`) **91 tests passed**; `Day 6 dbt validation` (`50351705413`) **35 build tests and 29 dbt tests passed**.
    - Commit `36f3bfa`: `FinOpsFlow CI` (`50514987840`) **Success**; `Day 6 dbt validation` (`50514987796`) **Success**.
  - **Day 20 Local Codespaces Validation (`36f3bfa`, synthetic inputs)**:
    - `1,000` AWS + `1,000` Azure -> `2,000` FOCUS rows; `270` telemetry rows; `30` DuckDB daily-spending rows.
    - `dbt debug` passed; `dbt build` (`35` results, `0` errors) and `dbt test` (`29` passed, `0` errors); `90` `daily_unit_economics` rows; `360` `daily_cost_data_quality` rows.
    - MAD anomaly report: `complete` with `4` report-only candidates; Streamlit `AppTest` passed across all 5 sections and health endpoint returned `HTTP 200`.
  - **Documented Limitations**:
    - Synthetic mock inputs only—no measured cost savings, production financial data, or real-world anomaly accuracy/false-positive benchmarks.
    - Four mandatory FOCUS 1.0 columns (`BillingPeriodStart`, `BillingPeriodEnd`, `ContractedCost`, `ListCost`) remain `null` due to raw mock omissions; full FOCUS certification is not claimed.
    - Managed Windows Application Control policies can block local `_duckdb` DLL loading (validated CI/runtime environment is Ubuntu 24.04).
  - **Future Scope**:
    - Connect real AWS CUR 2.0 and Azure MCA exports to populate missing FOCUS 1.0 billing-period and rate columns.
    - Calibrate anomaly detectors against labeled historical cloud spend and add gated alert integrations with human review.
- **Technical Explanation**:
  - Separating automated Ubuntu CI evidence, local Codespaces synthetic runs, and explicit schema/environment limitations provides a complete, defensible engineering handoff.
- **Suggested Visual or Architecture Diagram**:
  - Two-panel closing scorecard: Left = `Verified Evidence` (`CI Runs`, `dbt 35/29`, `Streamlit AppTest & HTTP 200`); Right = `Limitations & Roadmap` (`Synthetic Boundary -> Real CUR/MCA -> Production Calibration`).
- **Speaker Notes**:
  - Conclude by citing the verified CI run IDs and Day 20 synthetic Codespaces validation table, restating the synthetic-data and FOCUS-certification boundaries, and outlining how production cloud exports plug into the existing mappers.
