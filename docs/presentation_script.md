# FinOpsFlow presentation script

**Target length:** about 6 minutes (within the 5–7 minute target). The timings below total approximately 6:00 and leave a little room for pauses or a short live demo.

**Presenter note:** All billing and telemetry shown are synthetic. The project demonstrates pipeline behavior; it does not establish actual savings, production anomaly accuracy, or full FOCUS certification. Keep these boundaries visible throughout.

## Slide 1 — FinOpsFlow: Multi-Cloud Cost Intelligence & Unit Economics Engine

**Suggested speaking time:** 0:30

**Narration:** “FinOpsFlow is a small end-to-end pipeline for exploring cloud costs across AWS-style and Azure-style data. It brings those inputs into a common shape, analyzes them, and presents cost and unit-economics views. The billing and usage records are synthetic examples, so this is a demonstration of the engineering workflow—not real invoices or measured savings.”

**Key technical points:** Python and PyArrow handle the data flow; DuckDB supports SQL analytics; dbt builds the marts; Streamlit presents read-only views. The normalized output is FOCUS-shaped.

**Transition:** “The reason for a common pipeline is that each provider names and structures similar billing concepts differently.”

## Slide 2 — Why Multi-Cloud FinOps Needs Standardized Schemas & Transparent Quality Gates

**Suggested speaking time:** 0:35

**Narration:** “AWS and Azure exports describe costs, services, resources, and tags in different ways. If a pipeline silently turns missing values into zero, combines currencies, or drops unattributed records, the results can look more certain than they are. FinOpsFlow keeps billed and effective cost distinct, carries currency through aggregations, and makes data-quality states visible.”

**Key technical points:** `BilledCost` represents the billed or unblended amount; `EffectiveCost` represents the amortized amount used for effective-cost analysis. Missing data and exclusions should remain visible rather than being disguised as valid values.

**Transition:** “Here is how those safeguards fit into the complete flow.”

## Slide 3 — FinOpsFlow End-to-End Architecture & Execution Flow

**Suggested speaking time:** 0:40

**Narration:** “Synthetic billing and telemetry are written as Parquet inputs. The normalizer maps the provider-specific billing fields into the shared schema. DuckDB can query that Parquet for analytics, while dbt builds the unit-economics and quality marts. The dashboard reads the prepared outputs; it does not launch those upstream jobs.”

**Key technical points:** The pipeline separates ingestion, normalization, OLAP, anomaly reporting, dbt, and the dashboard. The dashboard is read-only. The runbook contains the reproducible commands for a full demo; there is no need to walk through those commands on this slide.

**Demo cue / evidence to show:** Point to the architecture flow on the slide. If a prepared environment is available, briefly show the dashboard landing page as a preview, without starting a build or generator. No dashboard screenshot file is listed in the repository, so use the live UI only if it is already running and populated.

**Transition:** “The first stage uses deterministic mock generators, which let us exercise the pipeline without presenting synthetic records as customer data.”

## Slide 4 — Reproducible Synthetic Cloud Billing & Telemetry Generators

**Suggested speaking time:** 0:35

**Narration:** “The project has separate generators for AWS-style billing, Azure-style billing, and daily active-user telemetry. They create repeatable examples with a fixed seed and representative services, regions, business units, and user tiers. Those examples give downstream steps predictable inputs for checking their contracts.”

**Key technical points:** The documented Day 20 run used 1,000 synthetic AWS rows, 1,000 synthetic Azure rows, and 270 synthetic telemetry rows. These are recorded local validation counts, not claims about live cloud accounts.

**Transition:** “Next, the normalizer maps the two billing formats into one explicit schema.”

## Slide 5 — Multi-Cloud Standardization into the 43-Column FOCUS-Shaped Schema

**Suggested speaking time:** 0:40

**Narration:** “The normalizer maps provider fields into a 43-column schema using FOCUS names. For example, it keeps billed cost and effective cost as separate concepts and maps tags into a consistent representation. Some inputs needed for full FOCUS coverage are not present in the mocks, so the corresponding output fields stay null. This is FOCUS-shaped normalization, not a certification claim.”

**Key technical points:** The documented synthetic run produced 2,000 normalized rows. The raw mocks omit billing-period dates, contracted rates, and list prices, among other fields; `BillingPeriodStart`, `BillingPeriodEnd`, `ContractedCost`, and `ListCost` therefore remain null. Do not describe the output as fully FOCUS compliant.

**Transition:** “With a stable schema, the analytics layer can query the data consistently.”

## Slide 6 — In-Process SQL Analytics Directly Over Parquet with DuckDB

**Suggested speaking time:** 0:35

**Narration:** “DuckDB creates an in-memory view over the normalized Parquet data, so the OLAP step can answer questions without rewriting that input. The queries cover provider and service totals, billed-versus-effective cost, trends, currencies, and data quality. Dates are handled in UTC, and currency stays part of the aggregation so unlike currencies are not added together.”

**Key technical points:** The view checks the expected 43-column contract. The analytics command emits a JSON report; its default database is in-memory.

**Transition:** “The next analysis looks for unusual changes, while keeping the decision with a human reviewer.”

## Slide 7 — Prior-Only Statistical & Point-in-Time Anomaly Detection

**Suggested speaking time:** 0:35

**Narration:** “The anomaly detector compares a day with earlier observations in its cohort. That prior-only baseline avoids using future values to judge the past. The detector also applies score and impact gates and reports exclusions. A candidate is a prompt for review, not an alert that has been sent or an action taken automatically.”

**Key technical points:** MAD is the default statistical method; IQR and an optional Isolation Forest are also available. Detection is report-only. The local synthetic validation recorded four candidates, which says nothing about accuracy on production spend or real-world false-positive rates.

**Transition:** “Alongside anomalies, dbt turns the billing and usage inputs into auditable unit-economics and quality marts.”

## Slide 8 — Unit Economics & Row-Level Data Quality Reconciliation in dbt

**Suggested speaking time:** 0:40

**Narration:** “The dbt models join eligible usage costs with daily active-user telemetry by date, business unit, and currency. They calculate cost per active user and cost per premium user, leaving a ratio null when its denominator is unavailable or zero. A separate quality mart gives source rows explicit statuses, so excluded or unmatched records can be examined.”

**Key technical points:** In the Day 20 Codespaces validation, `dbt build` recorded 35 results with zero errors, and `dbt test` recorded 29 passing tests with zero errors. The same evidence records 90 unit-economics rows and 360 data-quality rows. These are historical local results on the documented starting revision and synthetic inputs.

**Transition:** “The dashboard brings these prepared outputs together for exploration.”

## Slide 9 — Interactive Read-Only FinOps Dashboard

**Suggested speaking time:** 0:40

**Narration:** “The dashboard has five areas: overview, cost analytics, unit economics, data quality, and anomalies. Filters apply where a source supports them, and the views keep currencies separate. The app reads existing Parquet, marts, and an optional anomaly report; it does not generate data, build dbt models, or run detection.”

**Key technical points:** The recorded Day 20 AppTest rendered all five sections without exceptions or missing-data messages, and the Streamlit health endpoint returned HTTP 200. This was local validation, not a screenshot or a claim about every environment.

**Demo cue / evidence to show:** If the prepared dashboard is available, spend no more than 20 seconds switching between Overview and one of Unit economics or Data quality, then point out the currency filter and read-only boundary. Otherwise show the slide’s dashboard wireframe. The repository documentation records the AppTest and health result but does not identify saved dashboard screenshot files; do not label a new capture as existing evidence.

**Transition:** “I’ll close by separating what the evidence supports from the limitations and next steps.”

## Slide 10 — Verification Evidence, Known Limitations & Next Steps

**Suggested speaking time:** 0:30

**Narration:** “The evidence supports that the pipeline and dashboard behaved as expected in the documented synthetic runs. It does not show production savings, production anomaly accuracy, or full FOCUS certification. The recorded GitHub Actions results also apply to specific commits: runs 50351705173 and 50351705413 are tied to `dc10313478934f42078eddf48cebe3c2c682d8fd`; runs 50514987840 and 50514987796 are tied to `36f3bfa6158b526f640138b00fd66443826da64d`. A practical next step is connecting real provider exports and validating the additional fields and behavior they require.”

**Key technical points:** Local Day 20 results are distinct from CI results. Windows Application Control can block DuckDB native extension loading in some managed environments; the documented CI environment is Ubuntu 24.04 with Python 3.11. This is an environment limitation, not evidence that Windows is universally unsupported.

**Evidence to show:** Use the `Day 20 local Codespaces validation` table in `docs/verification_evidence.md` for local results, and its CI tables for run IDs and exact commits. Do not imply those CI runs tested the current repository HEAD. No screenshot evidence is specified in those records.

**Transition:** “That is FinOpsFlow: a transparent engineering demonstration with clear boundaries and a path to validate against real exports.”

## Closing statement

“FinOpsFlow demonstrates how multi-cloud cost data can move through normalization, analytics, quality checks, and a read-only dashboard. Its examples are synthetic, its anomaly output is for human review, and its normalized data is FOCUS-shaped rather than certified. The next step is validation with real provider exports and the fields they supply.”

## Likely evaluator questions

**Are these real AWS or Azure costs, and did the project save money?**

No. Billing and telemetry are synthetic mock examples. The project demonstrates software behavior and makes no claim of measured production savings.

**Is this FOCUS 1.0 certified?**

No. It normalizes into a 43-column FOCUS-shaped schema, but source mocks omit fields including billing-period dates, contracted rates, and list prices. Several output columns remain null; full certification is not claimed.

**Does an anomaly candidate trigger an alert or remediation?**

No. Detection writes a report for human review. There are no webhook alerts or automatic remediation, and synthetic histories do not establish production accuracy or false-positive rates.

**What do the test and CI results prove?**

They record pipeline checks on specific revisions and synthetic inputs. The 91-test CI result and the 35-build-test / 29-dbt-test result belong to commit `dc10313478934f42078eddf48cebe3c2c682d8fd`. The two successful workflow runs in the evidence record belong to `36f3bfa6158b526f640138b00fd66443826da64d`. The Day 20 Codespaces results are local evidence on that starting revision. None establishes production accuracy or validates the current HEAD.

**Can I run it on Windows?**

The runbook documents PowerShell commands, but managed Windows Application Control may block DuckDB native extension loading. The documented CI validation environment is Ubuntu 24.04 with Python 3.11; the project does not establish universal Windows compatibility.

**How are unit costs calculated?**

The unit-economics mart uses `EffectiveCost` and the UTC date of `ChargePeriodStart`, grouped by date, business unit, and currency. Multi-day charge periods are not prorated, and only nonnegative `Usage` costs enter the positive usage-cost numerator.
