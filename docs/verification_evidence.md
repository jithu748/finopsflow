# FinOpsFlow verification evidence

This record distinguishes the revision covered by the reported CI runs from the later README-only documentation change.

## CI-tested revision

The following run results were supplied for the project:

| Workflow | Run ID | Reported result | Verified commit |
| --- | ---: | --- | --- |
| FinOpsFlow CI | `50351705173` | 91 tests passed | `dc10313478934f42078eddf48cebe3c2c682d8fd` |
| Day 6 dbt validation | `50351705413` | 35 build tests and 29 dbt tests passed | `dc10313478934f42078eddf48cebe3c2c682d8fd` |

These results apply to commit `dc10313478934f42078eddf48cebe3c2c682d8fd` only.

## Later documentation-only revision

The README architecture diagram was subsequently corrected in commit `b98064284b3582a4b7a25d8b6bd42fa783dd7f2b`. That commit is later than the revision listed above and is documentation-only. The listed workflow results do not establish that the later commit passed CI; its CI status must be checked separately.

## Day 20 local Codespaces validation

This evidence records local Codespaces validation performed on starting revision `36f3bfa6158b526f640138b00fd66443826da64d` on 2026-12-20. It is local runtime evidence, separate from the GitHub Actions runs below. All billing and telemetry inputs were generated synthetic examples, not production data.

| Check | Local result |
| --- | --- |
| Synthetic AWS billing | 1,000 rows |
| Synthetic Azure billing | 1,000 rows |
| Combined normalized FOCUS-shaped dataset | 2,000 rows |
| Synthetic telemetry | 270 rows |
| DuckDB daily-spending output | 30 rows |
| `dbt debug` | Passed |
| `dbt build` | 35 total results, 0 errors (6 models, 18 data tests, 11 unit tests) |
| `dbt test` | 29 passed, 0 errors (18 data tests, 11 unit tests) |
| `daily_unit_economics` mart | 90 rows |
| `daily_cost_data_quality` mart | 360 rows |
| MAD anomaly report | Complete; 4 report-only candidates |
| Streamlit AppTest | All five sections rendered without exceptions or missing-data messages |
| Streamlit health endpoint | HTTP 200 |

These results validate local pipeline and dashboard behavior with synthetic inputs only. They do not establish production accuracy, actual cost savings, anomaly-detection performance on real data, or full FOCUS certification.

### GitHub Actions for the starting revision

The following GitHub Actions runs completed successfully for `36f3bfa6158b526f640138b00fd66443826da64d`:

| Workflow | Run | Result |
| --- | --- | --- |
| FinOpsFlow CI | [50514987840](https://github.com/jithu748/finopsflow/actions/runs/50514987840) | Success |
| Day 6 dbt validation | [50514987796](https://github.com/jithu748/finopsflow/actions/runs/50514987796) | Success |
