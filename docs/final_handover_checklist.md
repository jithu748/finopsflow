# FinOpsFlow final project handover checklist

Use this checklist to prepare and present the repository. The command sequence and troubleshooting details remain in the [demo runbook](demo_runbook.md); this document is a handover checklist, not a replacement runbook.

## Project overview

FinOpsFlow is a multi-cloud FinOps engineering demonstration. It generates synthetic AWS-style billing, Azure-style billing, and active-user telemetry; normalizes billing into the project's 43-column FOCUS-shaped schema; queries it with DuckDB; builds unit-economics and data-quality marts with dbt; runs report-only anomaly detection; and serves prepared outputs through a read-only Streamlit dashboard.

All generated billing and telemetry are synthetic. They are not provider invoices or production usage.

### Repository map

| Path | Purpose |
| --- | --- |
| `src/ingestion_focus/` | Synthetic AWS, Azure, and telemetry generators |
| `src/focus_etl/` | Shared schema, provider mappers, and normalizer |
| `src/olap/` | DuckDB analytics over normalized Parquet |
| `src/anomaly/` | Prior-only statistical and optional Isolation Forest reporting |
| `dbt_finops/` | Staging, unit-economics, quality models, and dbt tests |
| `dashboard/` | Read-only Streamlit app and data access |
| `tests/` | Automated tests and contracts |
| `docs/` | Runbook, evidence, limitations, outline, and speaker script |
| `deliverables/` | Final 10-slide PowerPoint presentation |
| `data/raw/`, `data/processed/` | Local generated inputs and outputs; ignored by Git |

## Environment and dependencies

- Use Python 3.11 for the documented CI environment. The evidence does not establish support for every OS or dependency version.
- Root `requirements.txt` declares: pandas `>=2.2.0`, PyArrow `>=15.0.0`, DuckDB `>=1.1.0`, dbt-duckdb `>=1.8.0`, scikit-learn `>=1.5.0`, requests `>=2.31.0`, pytest `>=8.0.0`, and Streamlit `>=1.57,<2.0`.
- The dbt GitHub Actions workflow separately pins dbt-duckdb 1.8.4. This is not an exact-version record for every dependency in the general CI workflow.
- Keep `dbt_finops/profiles.yml`, generated data, local DuckDB files, and optional anomaly JSON local. The profile example is `dbt_finops/profiles.example.yml`.
- A managed Windows Application Control policy may block DuckDB native extension loading. GitHub Actions validation is documented on Ubuntu 24.04; Windows compatibility is not established.
- For setup and environment troubleshooting, follow [demo_runbook.md](demo_runbook.md) and [environment_and_limitations.md](environment_and_limitations.md).

## Demo preparation

- [ ] Start at the repository root and check the current branch, working tree, and available disk space.
- [ ] Select an environment where Python 3.11 and DuckDB can load. Use the existing environment if prepared; installation commands are documented in the runbook.
- [ ] Confirm the expected repository files are present: source directories, `requirements.txt`, `dbt_finops/profiles.example.yml`, dashboard, and presentation deliverables.
- [ ] Check whether the expected local Parquet and DuckDB artifacts already exist. Do not treat their presence as evidence that they were produced by the current revision.
- [ ] If preparing a fresh demo, follow the runbook in order: synthetic billing generation, normalization, DuckDB analytics, anomaly report, telemetry generation, dbt profile/build/test, then dashboard launch.
- [ ] Keep the dashboard read-only during the demo. Build data and run detection before opening it; the dashboard does not run those steps.
- [ ] Open the deck and speaker script before presenting. If an actual PowerPoint launch check is needed, perform it in an available presentation application; repository package/XML checks do not establish that PowerPoint launched it.
- [ ] Keep the synthetic-data and FOCUS-shaped boundaries visible in narration and evaluator answers.

## Synthetic inputs and pipeline references

Follow the exact flags, expected paths, and troubleshooting steps in [demo_runbook.md](demo_runbook.md). The documented 30-day setup uses seed 42 and produces:

- AWS CUR-style mock: 1,000 rows at `data/raw/aws_cur_mock.parquet`.
- Azure billing-style mock: 1,000 rows at `data/raw/azure_billing_mock.parquet`.
- Normalized billing: combined 2,000-row, 43-column FOCUS-shaped Parquet at `data/processed/focus_normalized.parquet`.
- Daily active-user telemetry: 270 synthetic rows at `data/raw/daily_active_users_mock.parquet`.

Preparation order: generate AWS and Azure mocks; normalize them; run DuckDB analytics; generate the optional report-only anomaly JSON; generate telemetry; configure the local dbt profile; build and test dbt; then launch Streamlit. These are references to the runbook's complete commands, not additional commands to maintain here.

## Verification checklist

### DuckDB analytics

- [ ] Run the documented `src.olap.analytics` command over `focus_normalized.parquet`.
- [ ] Confirm it emits JSON and includes provider/service, trend, currency, billed-versus-effective, and data-quality outputs.
- [ ] Remember that the default database is in-memory and daily/monthly buckets use UTC `ChargePeriodStart`; do not combine currencies.

### Anomaly detection

- [ ] Run the documented MAD command with prior-history and impact gates if preparing a fresh report.
- [ ] Check report status, insufficient-history and exclusion counts, and candidates before presenting it.
- [ ] Label candidates as report-only human-review outputs. No webhook alerting or automatic remediation is implemented.

### dbt and unit economics

- [ ] Create local `dbt_finops/profiles.yml` from the example if needed; do not add it to the submission.
- [ ] Run `dbt debug`, `dbt build`, and `dbt test` using the runbook's repository-root-relative Parquet variables.
- [ ] Confirm the marts `daily_unit_economics` and `daily_cost_data_quality` exist in `data/processed/finopsflow_units.duckdb`.
- [ ] Explain that unit costs use `EffectiveCost` at the UTC `ChargePeriodStart` date and business-unit/currency grain; multi-day periods are not prorated, and missing or zero denominators produce null ratios.

### Dashboard

- [ ] Launch with the documented Streamlit command after dbt outputs exist.
- [ ] Inspect Overview, Cost analytics, Unit economics, Data quality, and Anomalies where the prepared data supports each view.
- [ ] Confirm filters apply only where supported and currency remains separate.
- [ ] Do not imply the dashboard generates data, runs dbt or anomaly detection, or writes upstream inputs.

## Presentation and speaker script

- [ ] Present [`FinOpsFlow_Final_Presentation.pptx`](../deliverables/FinOpsFlow_Final_Presentation.pptx), which contains 10 slides and speaker notes.
- [ ] Use [`presentation_script.md`](presentation_script.md) for the suggested six-minute narration, transitions, demo cues, and evaluator questions.
- [ ] Follow [`final_presentation_outline.md`](final_presentation_outline.md) for the approved slide order and scope.
- [ ] Distinguish recorded historical CI results from local synthetic validation; do not imply those records validate the current repository HEAD.
- [ ] The deck's dashboard graphic is an illustrative wireframe, not a dashboard screenshot.

## Evidence and screenshot checklist

- [x] Historical CI evidence recorded for commit `dc10313478934f42078eddf48cebe3c2c682d8fd`: run `50351705173` reported 91 tests passed; run `50351705413` reported 35 build tests and 29 dbt tests passed.
- [x] Successful GitHub Actions runs recorded for starting revision `36f3bfa6158b526f640138b00fd66443826da64d`: `50514987840` and `50514987796`.
- [x] Day 20 local Codespaces evidence recorded separately: synthetic 1,000 AWS + 1,000 Azure rows, 2,000 normalized rows, 270 telemetry rows, 30 daily-spending rows, dbt build 35 results / 0 errors, dbt test 29 passed / 0 errors, 90 unit-economics rows, 360 quality rows, four MAD report-only candidates, AppTest across five sections, and HTTP 200 health endpoint.
- [ ] Dashboard screenshots: **not identified as captured in the repository evidence**. Capture only if a live prepared dashboard is available; label any new capture with its environment/revision and synthetic-data status. Do not present a wireframe as a screenshot.
- [ ] Terminal or output screenshots for a fresh run: **not captured as part of the cited historical evidence**. If needed for a handover, capture the actual run and keep its environment, commit, and output context with it.
- [ ] PowerPoint application screenshot or launch evidence: **not captured/validated**. The PPTX package and XML checks are not an application launch test.
- [ ] Before showing any screenshot, check it contains no credentials, account identifiers, or unsanitized environment details.

The detailed historical record is in [verification_evidence.md](verification_evidence.md). The recorded evidence is software/pipeline behavior on synthetic inputs; it does not establish actual savings or production performance.

## Known limitations and evaluator discussion

- Billing and telemetry inputs are synthetic mock examples, not real AWS/Azure invoices, production usage, or labeled anomaly data.
- The 43-column output is FOCUS-shaped; full FOCUS 1.0 certification is not claimed. `BillingPeriodStart`, `BillingPeriodEnd`, `ContractedCost`, and `ListCost` remain null because source mock fields are unavailable. Other conditional/recommended values can also remain null.
- No actual cloud cost savings, production anomaly accuracy, false-positive rate, seasonality, or ground truth has been demonstrated. The four anomaly candidates are a historical synthetic-run count, not an accuracy result.
- Anomaly detection is report-only and requires human review and threshold tuning before operational interpretation.
- Unit-economics costs use `EffectiveCost` and the UTC date of `ChargePeriodStart`; multi-day charge periods are not prorated. Only nonnegative Usage costs enter the positive-usage numerator, and currency remains separate.
- CI results apply only to the exact commits documented in the evidence file. Day 20 local results apply to the recorded starting revision and synthetic inputs.
- Ubuntu 24.04 / Python 3.11 is the documented CI environment. Windows native-extension loading may be blocked by managed Application Control; universal Windows support is not established.
- Do not describe the deck's wireframe as a captured screenshot, or the normalized dataset as certified.

For detail, use [environment_and_limitations.md](environment_and_limitations.md) and the likely evaluator questions in [presentation_script.md](presentation_script.md).

## Final GitHub submission checklist

- [ ] Confirm the intended branch and compare local HEAD with the intended GitHub target before submission.
- [ ] Review `git status` and inspect the diff for each intended submission file.
- [ ] Stage only files explicitly approved for submission; check `git diff --cached --name-only` before committing.
- [ ] Keep local generated data, profile files, anomaly reports, and unrelated user changes out of the submission.
- [ ] Commit with a clear message only after review and authorization; push only when requested.
- [ ] After any authorized push, confirm the remote branch and final working-tree status.

## Remaining work before final demonstration

- [ ] Prepare or confirm the demo environment and local synthetic inputs; the recorded historical results are not a substitute for checking the current demo environment.
- [ ] Run the documented pipeline steps if the required artifacts are absent or stale, then review each command's actual output.
- [ ] Confirm dbt marts and the optional anomaly report are ready before opening the read-only dashboard.
- [ ] Capture clearly labeled screenshots only if needed; screenshots are not included in the cited evidence today.
- [ ] Rehearse the six-minute script and evaluator answers, especially synthetic data, null FOCUS fields, historical CI scope, Windows limitations, and report-only anomaly output.
- [ ] If actual slide-launch validation is required, open the deck using an available presentation application and record that check separately.
