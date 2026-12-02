# Fresh-database acceptance

## Environment and scope

Acceptance used a separate Compose project, `freight-acceptance`,
with a newly created PostgreSQL volume and the existing local application image.
Outputs were isolated under `artifacts/acceptance/`.

This verifies fresh-database initialization on the developer's machine.
It does not establish a clean image build, Windows compatibility, offline
reproduction, or dashboard browser acceptance against this new database.

## Verified results

| Check | Result |
| --- | --- |
| Official raw ZIPs | Matched source_mapping.md SHA-256 values |
| Prefect flow | All four tasks completed |
| FAF warehouse rows | 149086 |
| CFS warehouse rows | 857 |
| FAF export rows | 149086 |
| Dashboard account setup | Both views readable; fact-table INSERT denied |
| Actual dashboard login | Successfully queried both populated views |
| Four-model training | Completed; metrics matched the prior recorded run |
| Holdout observations per model | 13458 |
| Confusion matrix rows | 144 |
| Prediction rows across four models | 53832 |
| Model file consistency | All files shared the same official-data run ID |
| Input provenance | Training input hash matched this acceptance export |

Run ID: `f4d257d14a0f4c45a3a122dd8b146c6f`.

## Remaining acceptance

- Windows reproduction using architecture-compatible images.
- Offline execution with prepared images and local data.
- Final browser interaction checks and release review.
