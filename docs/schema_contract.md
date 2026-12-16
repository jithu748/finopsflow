# FinOpsFlow Data Schema Contract

This document records the implemented billing schema, telemetry input, and Day 6 model grains. The earlier 16-column billing sketch is retained below as historical context only; it is not the schema emitted by the current normalizer.

## 1. Implemented normalized billing schema

`src/focus_etl/normalization_utils.py` defines `FOCUS_1_0_COLUMNS` and `FOCUS_1_0_ARROW_SCHEMA`, the authoritative 43-column schema emitted by `src/focus_etl/normalizer.py` to `data/processed/focus_normalized.parquet`:

`AvailabilityZone`, `BilledCost`, `BillingAccountId`, `BillingAccountName`, `BillingCurrency`, `BillingPeriodEnd`, `BillingPeriodStart`, `ChargeCategory`, `ChargeClass`, `ChargeDescription`, `ChargeFrequency`, `ChargePeriodEnd`, `ChargePeriodStart`, `CommitmentDiscountCategory`, `CommitmentDiscountId`, `CommitmentDiscountName`, `CommitmentDiscountStatus`, `CommitmentDiscountType`, `ConsumedQuantity`, `ConsumedUnit`, `ContractedCost`, `ContractedUnitPrice`, `EffectiveCost`, `InvoiceIssuer`, `ListCost`, `ListUnitPrice`, `PricingCategory`, `PricingQuantity`, `PricingUnit`, `Provider`, `Publisher`, `RegionId`, `RegionName`, `ResourceId`, `ResourceName`, `ResourceType`, `ServiceCategory`, `ServiceName`, `SkuId`, `SkuPriceId`, `SubAccountId`, `SubAccountName`, `Tags`.

Costs use `EffectiveCost` for Day 6 unit economics. Currency and date come from `BillingCurrency` and `ChargePeriodStart`. AWS and Azure mapper output has `Tags` as a nullable canonical JSON object string; the generators include `BusinessUnit` in that object. Day 6 extracts that key without assigning a fallback. Missing/null/blank tags, malformed JSON, non-object JSON, and missing/blank `BusinessUnit` are classified in `daily_cost_data_quality` and excluded from attributed cost totals.

The Day 2 synthetic exports omit monthly billing cycle dates, contracted rates, list prices, SKU IDs, and availability zones. `BillingPeriodStart`, `BillingPeriodEnd`, `ContractedCost`, and `ListCost` are consequently null in the normalized output. Presence of the 43 columns does not mean the data is fully FOCUS-certified.

## 2. Day 6 telemetry input

`src/ingestion_focus/mock_telemetry_generator.py` writes `daily_active_users_mock.parquet` with this schema:

| Column | Type | Nullable | Meaning |
| --- | --- | --- | --- |
| `UsageDate` | DATE | No | UTC calendar date |
| `BusinessUnit` | STRING | No | `CoreApp`, `DataPlatform`, or `MLOps` |
| `UserTier` | STRING | No | `Free`, `Standard`, or `Premium` |
| `ActiveUsers` | INTEGER | No | Active users in that tier cohort, >= 0 |
| `ApiCalls` | INTEGER | No | API calls from that tier cohort, >= 0 |

Telemetry grain is one row per usage date, business unit, and tier. Tier cohorts are disjoint. `Premium` is explicitly the premium tier; the mart sums active users over all tiers for total active users and takes the premium-tier count for premium active users. The generated data is synthetic and demonstrates pipeline behavior only.

## 3. Day 6 dbt model contract

- `stg_focus_costs`: FOCUS input with UTC date, tag attribution status, and extracted business unit.
- `int_daily_cost_by_business_unit`: one row per UTC usage date, business unit, and currency. `positive_usage_cost` includes only nonnegative `Usage` charges; Purchase, Tax, Credit, Adjustment, and other category amounts remain separate.
- `int_daily_telemetry_by_business_unit`: one row per date and business unit; aggregates disjoint tier counts and API calls.
- `daily_unit_economics`: full outer join at date/business-unit grain, retaining currency for cost-side rows. Unmatched rows remain visible. Unit costs are null when a denominator is zero or missing.
- `daily_cost_data_quality`: provides one row per source-grain/primary-outcome/classification group, including processed, excluded, and unmatched costs or telemetry. Summing `record_count` by `source_name` reconciles to each input's row count. `validation_flags` separately records overlapping quality issues and must not be summed with primary outcomes. It records invalid dates, currencies, costs, attribution, charge categories, telemetry values, and duplicate telemetry grain. `effective_cost_amount` reports category amounts, including Purchase, Tax, Credit, Adjustment, and other categories, separately from unit economics.

Only nonnegative `Usage` charges contribute to positive usage cost. Purchase, Tax, Credit, Adjustment, and other charge categories are visible in quality output but not mixed into that numerator; credits and adjustments are not netted against it. Currency is never combined. `ChargePeriodStart` is assigned to its UTC calendar date; periods spanning multiple days are not prorated. Telemetry has no currency field, so telemetry-only rows have null billing currency.

## 4. Historical schema sketch (pre-Day 3)

The initial contract described a 16-column convenience schema using `ProviderName`, `UsageQuantity`, `UsageUnit`, and a top-level `BusinessUnit`. It was useful as an early design sketch, but does not match the implemented FOCUS output. In the implemented schema provider is `Provider`, usage fields are `ConsumedQuantity`/`ConsumedUnit`, and business-unit attribution is derived from `Tags`. Do not use the historical sketch as an input contract for current code.
