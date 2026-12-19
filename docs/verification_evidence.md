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
