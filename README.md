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
