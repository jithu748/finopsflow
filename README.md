# FinOpsFlow: Cloud Cost Intelligence & Unit Economics Engine

An end-to-end FinOps analytics pipeline that ingests synthetic multi-cloud billing data (AWS Cost & Usage Reports and Azure billing exports), normalizes it into a FOCUS-shaped schema, analyzes costs with **DuckDB**, computes unit economics with **dbt**, detects unusual spend with report-only anomaly methods, and presents existing outputs in a read-only **Streamlit** dashboard.

## Architecture

```mermaid
flowchart LR
    Billing[AWS and Azure mock billing] --> Normalize[FOCUS-shaped normalization]
    Normalize --> DuckDB[DuckDB OLAP analytics]
    DuckDB --> Anomaly[Report-only anomaly detection]
    Normalize --> DBT[dbt unit economics]
    Telemetry[Daily active users telemetry] --> DBT
    DuckDB --> Dashboard[Read-only Streamlit dashboard]
    Anomaly --> Dashboard
    DBT --> Dashboard
```

## Project Structure

```text
finopsflow/
|-- README.md
|-- requirements.txt
|-- docs/
|   |-- schema_contract.md
|   |-- demo_runbook.md
|   |-- environment_and_limitations.md
|   |-- verification_evidence.md
|   `-- final_handover_checklist.md
|-- deliverables/
|   `-- FinOpsFlow_Final_Presentation.pptx
|-- src/
|   |-- ingestion_focus/   # Synthetic billing and telemetry generators
|   |-- focus_etl/         # FOCUS schema, provider mappers, and normalizer
|   |-- olap/              # DuckDB analytics
|   `-- anomaly/           # Report-only cost anomaly detectors
|-- dbt_finops/            # Unit-economics models and tests
|-- dashboard/             # Read-only Streamlit dashboard
`-- tests/                 # Unit and contract tests
```

## Documentation & Deliverables

- [Demo Runbook](docs/demo_runbook.md): Step-by-step commands to generate synthetic data, normalize billing, build dbt models, and launch the dashboard.
- [Environment & Limitations](docs/environment_and_limitations.md): Validated Ubuntu 24.04 / Python 3.11 CI details, dependency ranges, and data/operational boundaries.
- [Verification Evidence](docs/verification_evidence.md): Recorded GitHub Actions CI runs and Day 20 Codespaces validation metrics.
- [Final Handover Checklist](docs/final_handover_checklist.md) and [Final Presentation Deck](deliverables/FinOpsFlow_Final_Presentation.pptx).

## Quick Start

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m pytest -v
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

## FOCUS 1.0 Normalization Engine (Day 3)

### Normalization Architecture
`src/focus_etl/` implements a modular multi-cloud ETL pipeline that transforms provider-native Parquet exports into a unified **43-column FOCUS 1.0** schema without altering the raw datasets:
- [`src/focus_etl/normalization_utils.py`](src/focus_etl/normalization_utils.py): Defines the canonical 43-column `FOCUS_1_0_ARROW_SCHEMA`, JSON tag normalization, data quality validators, and PyArrow Parquet writer.
- [`src/focus_etl/aws_mapper.py`](src/focus_etl/aws_mapper.py): Maps AWS CUR columns (`lineItem/*`, `bill/*`, `product/*`, `pricing/*`, `resourceTags/user:*`) into FOCUS 1.0 dimensions and metrics.
- [`src/focus_etl/azure_mapper.py`](src/focus_etl/azure_mapper.py): Maps Azure billing columns (`BillingAccountId`, `SubscriptionId`, `MeterCategory`, `CostInBillingCurrency`, `AmortizedCost`, `Tags`, etc.) into the same FOCUS 1.0 schema.
- [`src/focus_etl/normalizer.py`](src/focus_etl/normalizer.py): Orchestrates reading both raw Parquet inputs, mapping records, schema alignment, combined validation, and writing `data/processed/focus_normalized.parquet`.

### Provider-to-FOCUS 1.0 Mapping Summary
- **AWS CUR (`aws_mapper.py`)**:
  - `bill/BillingEntity` -> `Provider` (`"AWS"`), `Publisher`, `InvoiceIssuer` (`"AWS"`)
  - `bill/PayerAccountId` -> `BillingAccountId`; `lineItem/UsageAccountId` -> `SubAccountId`
  - `lineItem/UnblendedCost` -> `BilledCost`; `lineItem/NetAmortizedCost` -> `EffectiveCost`
  - `lineItem/UsageAmount` & `pricing/unit` -> `ConsumedQuantity`/`PricingQuantity` & `ConsumedUnit`/`PricingUnit`
  - `lineItem/UsageStartDate` & `lineItem/UsageEndDate` -> `ChargePeriodStart` & `ChargePeriodEnd`
  - `product/ProductName` -> `ServiceCategory` (`Compute`, `Storage`, `Databases`) & `ServiceName` (`Amazon EC2`, `Amazon S3`, `Amazon RDS`, `AWS Lambda`)
  - `lineItem/LineItemType` -> `ChargeCategory`, `PricingCategory`, `ChargeFrequency`, and commitment metadata (`SavingsPlanCoveredUsage` / `DiscountedUsage`)
  - `lineItem/ResourceId` (ARN) -> `ResourceId`, `ResourceType`, `ResourceName`; `product/region` -> `RegionId`, `RegionName`
  - `resourceTags/user:*` -> canonical JSON object string in `Tags`
- **Azure Billing (`azure_mapper.py`)**:
  - `PublisherType` (`"Azure"`) -> `Provider` (`"Azure"`), `Publisher` (`"Microsoft"`), `InvoiceIssuer` (`"Microsoft"`)
  - `BillingAccountId` -> `BillingAccountId`; `SubscriptionId` -> `SubAccountId`
  - `CostInBillingCurrency` -> `BilledCost`; `AmortizedCost` -> `EffectiveCost` (verified against `mock_azure_generator.py`, where `CostInBillingCurrency` is billed usage cost and `AmortizedCost` reflects Reservation/SavingsPlan discounting)
  - `Quantity` & `UnitOfMeasure` -> `ConsumedQuantity`/`PricingQuantity` & `ConsumedUnit`/`PricingUnit`
  - `ServicePeriodStartDate` & `ServicePeriodEndDate` -> `ChargePeriodStart` & `ChargePeriodEnd`
  - `MeterCategory` -> `ServiceCategory` (`Compute`, `Storage`, `Databases`, `Networking`) & `ServiceName`
  - `ChargeType` & `PricingModel` -> `ChargeCategory`, `PricingCategory`, `ChargeFrequency`, and commitment metadata (`Reservation` / `SavingsPlan`)
  - `ResourceId` (ARM path) -> `ResourceId`, `ResourceType`, `ResourceName`; `ResourceLocation` -> `RegionId`, `RegionName`
  - `Tags` -> validated canonical JSON object string

### CLI Execution
```powershell
python -m src.focus_etl.normalizer --aws-input data/raw/aws_cur_mock.parquet --azure-input data/raw/azure_billing_mock.parquet --output data/processed/focus_normalized.parquet
```
Running `python -m src.focus_etl.normalizer` without flags uses those exact default paths.

### Validation Rules & Output Dataset
- **Output file**: `data/processed/focus_normalized.parquet` (43 FOCUS 1.0 columns, Snappy-compressed PyArrow Parquet, ignored by `.gitignore`).
- **Validation checks** (`validate_focus_normalized_record`):
  - Verifies presence of all 43 FOCUS 1.0 columns (`Provider`, `Publisher`, `InvoiceIssuer`, etc.—not `ProviderName`/`PublisherName`).
  - Requires finite numeric cost/quantity types and rejects missing costs instead of substituting `0`.
  - Allows negative/zero costs for `Credit` and `Adjustment` charges, while rejecting negative costs for `Usage`, `Purchase`, and `Tax`.
  - Enforces UTC timestamps with `ChargePeriodStart < ChargePeriodEnd`, 3-letter uppercase ISO `BillingCurrency`, supported `Provider` values (`AWS`, `Azure`), non-blank `ResourceId` when present, and valid JSON object `Tags`.

### Known Limitations
- Because the raw Day 2 synthetic exports omit monthly billing cycle dates, contracted rates, list prices, SKU IDs, and availability zones, this pipeline does **not** fabricate values or claim full FOCUS 1.0 certification compliance.
- Specifically, four FOCUS 1.0 mandatory columns (`BillingPeriodStart`, `BillingPeriodEnd`, `ContractedCost`, `ListCost`) and several conditional/recommended columns (`AvailabilityZone`, `BillingAccountName`, `ChargeClass`, `CommitmentDiscountId`, `CommitmentDiscountName`, `ContractedUnitPrice`, `ListUnitPrice`, `SkuId`, `SkuPriceId`, `SubAccountName`) remain `null` in `focus_normalized.parquet`.
- `ChargeDescription` is deterministically composed from provider product/operation/meter columns because raw line-item description columns are absent in the Day 2 mocks.
- Azure `ResourceGroup` is not mapped into `SubAccountName` because FOCUS `SubAccountName` represents the sub-account (subscription) display name rather than a resource group.

## DuckDB OLAP Analytics Engine (Day 4)

`src/olap/` provides an isolated DuckDB query layer over the Day 3 normalized Parquet file. It uses the 43-column schema declared by `src/focus_etl/normalization_utils.py`; it does not use the older Day 1 schema in `src/focus_etl/schema.py`. The engine opens an in-memory DuckDB database by default and creates a reusable `normalized_costs` view over the existing Parquet file. It reads the file in place and does not rewrite it.

Run all analytics from the repository root:

```powershell
python -m src.olap.analytics
```

Choose another normalized input or a persistent DuckDB database with:

```powershell
python -m src.olap.analytics --input data/processed/focus_normalized.parquet --database data/processed/finopsflow.duckdb
```

The CLI prints JSON. The report includes billed and effective totals by provider, service and provider/service breakdowns, daily and monthly trends, the top ten services by effective cost, billed-versus-effective differences, currency totals, and a data-quality summary. The Python `DuckDBAnalytics` context manager exposes the same reports individually and closes the DuckDB connection when the context exits. Reusable query text is in `src/olap/queries.py`.

Example output shape (values are computed from the selected input at runtime):

```json
{
  "billed_by_provider": [
    {"provider": "<from input>", "currency": "<from input>", "record_count": "<computed>", "billed_cost": "<computed>"}
  ],
  "daily_spending": [
    {"usage_date": "<ChargePeriodStart date>", "currency": "<from input>", "record_count": "<computed>", "billed_cost": "<computed>", "effective_cost": "<computed>"}
  ],
  "data_quality": {"record_count": "<computed>", "billing_period_start_populated_count": "<computed>", "billing_period_end_populated_count": "<computed>"}
}
```

Daily trends use the UTC calendar date of `ChargePeriodStart`; monthly trends use its UTC calendar month. DuckDB connections are configured for UTC, and the date queries convert timezone-aware values explicitly to UTC before bucketing. They do not use `BillingPeriodStart` or `BillingPeriodEnd`, which can be null in the Day 3 dataset. The data-quality summary reports how many billing-period values are populated. Aggregations preserve null cost sums when every value in a group is null, while empty inputs return empty aggregation lists and a zero record count. The engine checks for the required FOCUS column names but does not certify the file as fully FOCUS-compliant; Day 3's documented unavailable mandatory fields remain unavailable.

Dedicated tests use temporary Parquet files and leave the checked-in or local billing datasets untouched:

```powershell
python -m pytest tests/test_olap_analytics.py -q
```

## Cloud Cost Anomaly Detection (Day 5)

`src/anomaly/` detects unusual daily effective costs from the Day 3 normalized FOCUS Parquet file. It opens the existing `DuckDBAnalytics` read-only view, aggregates by UTC day, provider, service, currency, and charge category, then scores aggregated series. The input Parquet is never rewritten. Optional `SubAccountId` and `RegionId` grouping creates separate series; currencies and charge categories are always kept separate. Results are report-only; this feature does not send webhook alerts.

The default detector uses a rolling median and median absolute deviation (MAD), calculated from prior observations only. IQR scoring is available as an alternative. Both methods require configurable minimum history, score threshold, absolute impact, and percentage impact. Zero-MAD/IQR series use a small scale floor and still pass the impact gates. Credits and adjustments are counted separately as excluded from scoring and do not enter positive-spend baselines. Short histories are returned with `insufficient_history` status; missing or invalid inputs are counted in `excluded_records` and set the report status to `invalid_data`.

Isolation Forest is an optional secondary method over log-scaled daily cost and prior-relative change features. It is fitted separately for each scored date using only earlier observations in the provider/service/currency/account/region/charge-category cohort. Score calibration also uses only that date's prior training observations. The fixed random seed is 42. Each observed day receives a status with its prior `HistoryCount` and usable `TrainingCount`; short histories are explicitly marked `insufficient_history`. It is not required for MAD/IQR and should be used cautiously on short or synthetic histories; its scores are less directly interpretable than the statistical baseline.

Date-range runs keep observations before `--start-date` as warm-up history, exclude observations after `--end-date` from scoring, and return anomalies/statuses only inside the requested range. Records with a null or missing `ChargePeriodStart` are never assigned a date; they are included in the report input and counted under `missing_charge_period_start` for every date filter. Metadata separately reports source records read, warm-up records, post-end records, and unassignable timestamp records. `excluded_records` uses one primary reason per record for reconciliation; `charge_category_exclusions` is a separate classification count and can overlap when a credit or adjustment also has a missing timestamp. Rolling windows count prior observed daily periods, which may span non-consecutive calendar days. Missing billing dates are not silently filled with zero-cost observations.

Run from the repository root:

```powershell
python -m src.anomaly.detector --input data/processed/focus_normalized.parquet --method mad --min-history 7 --threshold 3.5 --min-absolute-impact 1 --min-percentage-impact 50 --output anomaly_report.json
```

Supported methods are `mad`, `iqr`, `isolation_forest`, and `all` (`all` returns MAD and IQR candidates separately). Optional flags include `--window`, `--start-date YYYY-MM-DD`, `--end-date YYYY-MM-DD`, `--group-account`, and `--group-region`. JSON is printed to stdout and optionally written to the requested report path. No result is inferred or embedded in this documentation.

Example report shape (values are produced at runtime):

```json
{
  "run_metadata": {"input_path": "<path>", "detection_method": "mad", "mode": "report_only", "source_records_read": "<count>", "warmup_input_records": "<count>", "outside_date_range_records": "<count>", "missing_charge_period_start_records": "<count>"},
  "record_counts": {"input_records": "<count>", "processed_records": "<count>", "excluded_records": "<count>"},
  "observation_counts": {"scored_daily_observations": "<count>", "insufficient_history_daily_observations": "<count>"},
  "excluded_records": {"missing_charge_period_start": "<count>", "missing_cost": "<count>", "credit_records": "<count>", "adjustment_records": "<count>"},
  "charge_category_exclusions": {"credit_records": "<count>", "adjustment_records": "<count>"},
  "status": "complete",
  "insufficient_history_count": "<count>",
  "anomaly_counts": {"total": "<count>", "by_provider": {}, "by_service": {}, "by_currency": {}, "by_severity": {}},
  "anomalies": [{"Provider": "<provider>", "ServiceName": "<service>", "BillingCurrency": "<currency>", "Date": "<date>", "ObservedCost": "<value>", "ExpectedCost": "<value>", "AbsoluteDelta": "<value>", "PercentageDelta": "<value or null>", "AnomalyScore": "<score>", "DetectionMethod": "mad", "Severity": "<severity>", "Explanation": "<reason>"}]
}
```

The AWS and Azure inputs are synthetic mock billing, not production histories or labeled anomaly data. Their generated usage windows and occasional high quantities are useful for software checks but do not establish real-world seasonality, a validated false-positive rate, or ground-truth anomalies. A human should review report-only candidates and tune impact thresholds before operational use.

## Unit Economics with dbt and DuckDB (Day 6)

Day 6 adds a synthetic daily active-user telemetry generator and a dbt-duckdb pipeline. It reads the existing normalized FOCUS Parquet as an external source and never rewrites that file. The current `data/processed/focus_normalized.parquet` and the generated telemetry output are inputs; dbt writes its local DuckDB models to `data/processed/finopsflow_units.duckdb`.

Generate a separate telemetry dataset (this does not touch AWS/Azure billing inputs or normalized FOCUS output):

```powershell
python -m src.ingestion_focus.mock_telemetry_generator --start-date 2026-12-01 --days 30 --seed 42 --output data/raw/daily_active_users_mock.parquet
```

After installing the dependencies already declared in `requirements.txt`, create a local `dbt_finops/profiles.yml` from `dbt_finops/profiles.example.yml`, then run from the repository root:

```powershell
dbt debug --project-dir dbt_finops --profiles-dir dbt_finops
dbt build --project-dir dbt_finops --profiles-dir dbt_finops --vars '{focus_parquet: data/processed/focus_normalized.parquet, telemetry_parquet: data/raw/daily_active_users_mock.parquet}'
```

The principal output is `daily_unit_economics`, at date/business-unit/currency grain. `daily_cost_data_quality` assigns every source row an exclusive primary outcome and a separate classification; primary counts reconcile to each input source count. Its secondary `validation_flags` can overlap and are not additive. The model reports invalid dates/currency/costs, attribution and telemetry validation failures, unmatched rows, and charge-category treatment. Only nonnegative `Usage` charges contribute to `positive_usage_cost`; Purchase, Tax, Credit, Adjustment, and unsupported categories are reported separately with amounts. All costs use `EffectiveCost`, grouped on the UTC date of `ChargePeriodStart`; currencies are never combined. Costs without a valid non-empty string `BusinessUnit` tag are not attributed. Premium users are rows where `UserTier` is `Premium`; tier cohorts are disjoint, so total active users are summed across tiers without double-counting. A zero or missing denominator produces a null unit cost.

The provided telemetry and billing datasets are synthetic and demonstrate pipeline behavior, not actual business performance. Billing periods are unavailable in the current source mocks, and multi-day cost periods are assigned to their UTC start date rather than prorated. This pipeline does not claim full FOCUS certification. Detailed model assumptions and limitations are in [`dbt_finops/README.md`](dbt_finops/README.md).

## Read-Only FinOps Dashboard (Day 7)

The Streamlit dashboard presents existing DuckDB OLAP reports, Day 6 dbt marts, and an optional previously generated Day 5 anomaly JSON report. It does not run dbt or anomaly detection, and does not write input Parquet, the DuckDB database, or anomaly reports. Synthetic mock billing and telemetry are labeled as examples, not production financial data. Spend totals and charts remain separated by currency.

Install dependencies from the repository root (Streamlit `>=1.57,<2.0` is declared in `requirements.txt`):

```powershell
pip install -r requirements.txt
```

Prepare normalized FOCUS and telemetry Parquet inputs using the existing Day 2/3 and Day 6 commands. Create `dbt_finops/profiles.yml` from `profiles.example.yml` if needed, then explicitly build the dbt outputs before launching:

```powershell
dbt build --project-dir dbt_finops --profiles-dir dbt_finops --vars '{focus_parquet: data/processed/focus_normalized.parquet, telemetry_parquet: data/raw/daily_active_users_mock.parquet}'
streamlit run dashboard/app.py
```

Defaults are `data/processed/focus_normalized.parquet`, `data/processed/finopsflow_units.duckdb`, and an optional `anomaly_report.json` in the repository root; paths can be changed in the sidebar. To create an anomaly report separately, use the existing Day 5 CLI, for example `python -m src.anomaly.detector --input data/processed/focus_normalized.parquet --output anomaly_report.json`, then enter its path in the dashboard.

The unit-economics mart contains date, business unit, and billing currency but no provider. The quality mart has no provider dimension, and telemetry quality rows have no currency. Filters apply only where those dimensions exist in a source. Missing FOCUS/dbt inputs produce setup guidance; the anomaly report is optional. See `dbt_finops/README.md` for model contracts and input details.
