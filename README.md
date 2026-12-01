# Freight Flow Intelligence Platform

A shared three-member project analyzing 2022 U.S. domestic interstate freight
flows. FAF6 is the primary analytics and machine learning source; CFS GAS01
provides supplementary state-level transport-mode statistics. Machine learning
is part of the shared platform and predicts the dominant mode for a state pair
and commodity group.

## Team

| Member | Branch | Responsibility |
| --- | --- | --- |
| A | `feat/data-warehouse` | Source inspection, Polars, PostgreSQL, SQL, and ERD |
| B / Shenghuan (team lead) | `feat/ml-modeling` | Labels, state-pair splitting, four-model comparison, evaluation, and release coordination |
| C | `feat/pipeline-platform` | Prefect, Docker Compose, GitHub Actions, Streamlit, and offline images |

## Start here

1. Read [Team workflow](docs/team_workflow.md) for ownership, first tasks, reviews, and deliverables.
2. Read [Data contract](docs/data_contract.md) for sources, interfaces, labels, and the synthetic fixture.
3. Maintain the [LLM use log](docs/llm_use_log.md), including human verification.

## Current implementation status

This commit is the project kickoff skeleton: documentation, environment
placeholders, minimal Python package markers, and synthetic test data. The actual
pipelines, warehouse transformations, model training and evaluation, CI, and
dashboard will be implemented by the three members on their feature branches.

Official ZIP headers, units, field mappings, and suppression codes still need
inspection. The fixture is synthetic and is not evidence about real freight
flows. Runtime will default to local snapshots once implemented. Raw data,
generated artifacts, secrets, and offline image archives stay out of Git.
