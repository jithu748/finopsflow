# FinOpsFlow Data Schema Contract

This document defines the standardized target schemas shared across ingestion, OLAP storage, `dbt` unit economics modeling, and anomaly detection.

## 1. Normalized Cloud Billing Schema (FOCUS 1.0 Core)

Both AWS Cost & Usage Reports (CUR) and Azure Billing exports map into this unified schema:

| Column | Type | Nullable | Description |
| :--- | :--- | :--- | :--- |
| `ChargePeriodStart` | TIMESTAMP | No | UTC start timestamp of the usage/charge window |
| `ChargePeriodEnd` | TIMESTAMP | No | UTC end timestamp of the usage/charge window |
| `ProviderName` | STRING | No | Cloud vendor (`AWS`, `Azure`) |
| `BillingAccountId` | STRING | No | Cloud billing account or subscription ID |
| `SubAccountId` | STRING | Yes | Linked AWS account / Azure subscription / resource group |
| `ServiceCategory` | STRING | No | Standardized category (`Compute`, `Storage`, `Database`, `Networking`, `Analytics`) |
| `ServiceName` | STRING | No | Standardized service name (e.g., `Virtual Machines`, `Managed Database`) |
| `ResourceId` | STRING | Yes | Unique cloud resource identifier |
| `RegionId` | STRING | Yes | Cloud region (e.g., `us-east-1`, `eastus`) |
| `ChargeCategory` | STRING | No | Charge type (`Usage`, `Purchase`, `Tax`, `Credit`) |
| `EffectiveCost` | DOUBLE | No | Amortized effective cost in `BillingCurrency` (must be >= 0 for `Usage`) |
| `BilledCost` | DOUBLE | No | Invoiced billed cost in `BillingCurrency` |
| `BillingCurrency` | STRING | No | ISO 4217 currency code (e.g., `USD`) |
| `UsageQuantity` | DOUBLE | Yes | Consumed resource quantity |
| `UsageUnit` | STRING | Yes | Unit of measurement (e.g., `Hours`, `GB-Month`, `Requests`) |
| `BusinessUnit` | STRING | No | Internal cost center / team tag (`CoreApp`, `DataPlatform`, `MLOps`) |

### Key Vendor Mapping Examples
- **AWS CUR:** `lineItem/UnblendedCost` -> `BilledCost` & `EffectiveCost`; `product/ProductName` (`AmazonEC2`) -> `ServiceCategory = "Compute"`, `ServiceName = "Virtual Machines"`.
- **Azure Billing:** `CostInBillingCurrency` -> `BilledCost` & `EffectiveCost`; `MeterCategory` (`Virtual Machines`) -> `ServiceCategory = "Compute"`, `ServiceName = "Virtual Machines"`.

## 2. Application Telemetry Schema (`daily_active_users`)

Used by `dbt` to compute **Cost per Active User** and **Cost per Premium User**:

| Column | Type | Nullable | Description |
| :--- | :--- | :--- | :--- |
| `UsageDate` | DATE | No | Calendar date (UTC) |
| `BusinessUnit` | STRING | No | Product/business unit matching billing tags |
| `UserTier` | STRING | No | Segment (`Free`, `Standard`, `Premium`) |
| `ActiveUsers` | INTEGER | No | Daily Active Users count (>= 0) |
| `ApiCalls` | INTEGER | No | Total API calls generated on `UsageDate` (>= 0) |
