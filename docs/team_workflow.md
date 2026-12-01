# Team workflow

All three members contribute to one Freight Flow Intelligence Platform.
B is Shenghuan, the team lead; ML is a component of the shared platform.

## Ownership and first tasks

| Member | Feature branch | Ownership | First task |
| --- | --- | --- | --- |
| A | `feat/data-warehouse` | Inspect both official ZIPs; implement Polars ingestion, PostgreSQL, SQL, and ERD | Record actual headers, units, and source-to-contract field mappings for both ZIPs |
| B / Shenghuan | `feat/ml-modeling` | Labels, state-pair grouping, four-model comparison, evaluation, and release coordination | Write label and split tests using the shared fixture, including the NC-to-VA label/share, reverse-pair leakage, and ties |
| C | `feat/pipeline-platform` | Prefect, Docker Compose, GitHub Actions, Streamlit, and offline container images | Start a test database and set up CI |

A owns the export logic; C calls it from Prefect. B consumes the Parquet export
and publishes ML artifacts for C's dashboard. Agree on interface changes in
[the data contract](data_contract.md) before changing producers or consumers.
B will document the four model choices and evaluation protocol during implementation.

## Git and review

- Each member uses their own GitHub account to commit to their feature branch.
- Open a pull request and have another member review it before integration.
- Keep changes within the assigned role and coordinate shared interface changes.
- Include relevant checks and update the LLM use log in each PR.
- Shenghuan coordinates integration and release readiness.

## Final deliverables

- GitHub repository link.
- A report of fewer than 15 pages and a one-page executive summary.
- A 5–10 page slide deck.
- A 5–10 minute video.
- Three-member contribution statement and disclosure of all LLM use, including human verification.

This bootstrap creates agreements and fixtures only. Pipelines, training, CI,
dashboard code, and offline images are subsequent implementation work.
