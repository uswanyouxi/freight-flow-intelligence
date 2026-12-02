# Freight Flow Intelligence Platform

A shared three-member platform analyzing 2022 U.S. domestic interstate
freight flows. FAF6 supplies the main analytics and machine learning data.
CFS GAS01 supplies separate origin-state transportation statistics.

The classifier predicts the dominant transportation mode by estimated
tonnage for a directed state pair and commodity group.

## Team

| Member | Branch | Responsibility |
| --- | --- | --- |
| A | `feat/data-warehouse` | Source inspection, Polars, PostgreSQL, SQL, and ERD |
| B / Shenghuan (team lead) | `feat/ml-modeling` | Labels, state-pair splitting, four-model comparison, evaluation, and release coordination |
| C | `feat/pipeline-platform` | Prefect, Docker Compose, GitHub Actions, Streamlit, and offline images |

## Documentation

- [Team workflow](docs/team_workflow.md)
- [Data contract](docs/data_contract.md): initial shared contract; consult source mapping and ML documentation for implemented details.
- [Source mapping and checksums](docs/source_mapping.md)
- [Warehouse ERD](docs/erd.md)
- [Model methods, output schema, and evaluation](docs/ml_training.md)
- [Architecture and engineering principles](docs/architecture.md)

## Implemented functionality

- Local official ZIP ingestion and Polars transformation.
- PostgreSQL warehouse, analytics views, and business SQL.
- Prefect orchestration: validate, clean, load, and export.
- Docker application image and PostgreSQL service.
- Four-model evaluation with undirected-state-pair holdout splitting.
- Streamlit dashboard for FAF, CFS, and model results.
- Dashboard account with SELECT access to the two analytics views.
- Component, pipeline, rollback, and dashboard rendering tests.
- GitHub Actions running the test suite.

Official snapshot runs produced 149,086 FAF rows and 857 CFS rows.
Synthetic fixtures are used for automated tests, not freight findings.

Windows offline reproduction and final release acceptance remain pending.

## Requirements

- Docker with Docker Compose.
- Network access for initial downloads and image building.
- The two official ZIP files below.
- Run all commands from the repository root.

The Docker workflow does not require a host Python installation.
The application image uses Python 3.11.

## 1. Configure local passwords

For a new checkout, copy the example once:

```bash
cp .env.example .env
```

Generate two separate passwords:

```bash
openssl rand -hex 24
openssl rand -hex 24
```

Put one value in `POSTGRES_PASSWORD` and the other in
`DASHBOARD_PASSWORD` inside `.env`. Do not commit this file.

Compose supplies container database URLs automatically. The blank
`DATABASE_URL` and `DASHBOARD_DATABASE_URL` entries are optional host
configuration placeholders.

Changing `POSTGRES_PASSWORD` in `.env` does not change an existing
database volume's password.

## 2. Prepare official data

```bash
mkdir -p data/raw data/processed artifacts

curl --fail --location --retry 3 \
  https://faf.ornl.gov/faf6/data/Download_Files/ZIP/FAF6.0_State.zip \
  -o data/raw/FAF6.0_State.zip

curl --fail --location --retry 3 \
  https://www2.census.gov/programs-surveys/cfs/data/2022/CF2200A01.zip \
  -o data/raw/CF2200A01.zip

unzip -t data/raw/FAF6.0_State.zip
unzip -t data/raw/CF2200A01.zip
shasum -a 256 data/raw/*.zip
```

Compare hashes with `docs/source_mapping.md` before analysis.
On Windows, files may be downloaded manually to the same paths;
PowerShell `Get-FileHash -Algorithm SHA256` can verify their hashes.

Raw data and generated artifacts stay outside Git.

## 3. Build and run the pipeline

```bash
docker compose build pipeline
docker compose up -d --wait db
docker compose run --rm pipeline
```

The pipeline validates the ZIPs, invokes A's transformation and transactional
loading code, and exports:

```text
artifacts/faf_mode_flows.parquet
```

FAF scope is 2022, domestic trade (`trade_type=1`), and different origin
and destination states. CFS statistics remain separate.

## 4. Train and evaluate all four models

```bash
docker compose run --rm pipeline \
  python -m freight.ml.train \
  --input artifacts/faf_mode_flows.parquet \
  --output-dir artifacts/ml \
  --data-kind official \
  --models all \
  --seed 17 \
  --holdout-fraction 0.2 \
  --other-unknown-mode-codes 7
```

Outputs:

- `artifacts/ml/metrics.json`
- `artifacts/ml/confusion_matrix.csv`
- `artifacts/ml/holdout_predictions.csv`

The primary evaluation metric is Macro-F1. All four models use the same
holdout state pairs. The current output schema remains `0.1-draft`;
see the ML documentation for field definitions.

## 5. Initialize the dashboard account

After the pipeline has created the analytics views, run this Bash command:

```bash
(
  set -a
  source .env
  set +a

  docker compose -f compose.yaml -f compose.dashboard.yaml run --rm \
    -e DASHBOARD_PASSWORD \
    pipeline python -m freight.setup_dashboard
)
```

This creates or updates the dashboard login and checks view SELECT
permissions and the absence of fact-table INSERT permissions.

For PowerShell, set `$env:DASHBOARD_PASSWORD` to the value from your
local `.env`, then run:

```powershell
docker compose -f compose.yaml -f compose.dashboard.yaml run --rm -e DASHBOARD_PASSWORD pipeline python -m freight.setup_dashboard
Remove-Item Env:DASHBOARD_PASSWORD
```

## 6. Start the dashboard

```bash
docker compose -f compose.yaml -f compose.dashboard.yaml up -d dashboard
```

Open http://127.0.0.1:8502.

- FAF: destinations and mode shares for the selected route and commodity.
- CFS: separate origin-state statistics with suppression flags.
- Models: metric comparison, confusion matrix, and held-out examples.

Missing model files do not prevent the data sections from rendering.
The dashboard checks model run IDs and warns if the input Parquet hash
differs from the training input hash.

After rebuilding the application image, rerun the dashboard startup command
to recreate its container with the updated image.

## Tests

Tests using PostgreSQL require a dedicated database whose name ends in
`_test`. Never point them at the analysis database.

Create the local test database once:

```bash
docker compose exec db createdb -U freight freight_test
```

Run the suite from Bash:

```bash
(
  set -a
  source .env
  set +a

  export TEST_DATABASE_URL="postgresql://freight:${POSTGRES_PASSWORD}@db:5432/freight_test"

  docker compose -f compose.yaml -f compose.dashboard.yaml run --rm \
    -e TEST_DATABASE_URL \
    -v "$PWD/tests:/app/tests:ro" \
    pipeline sh -c \
    'python -m pip install pytest==9.2.0 && python -m pytest -v -s -ra tests/'
)
```

The temporary test container installs pytest; this command requires network
access unless a test image is prepared separately.

GitHub Actions installs `requirements-test.txt` and runs the same test
directory against a temporary PostgreSQL service.

Coverage includes source transformations, ML components, synthetic
raw-to-export processing, repeat loads, transaction rollback, and
dashboard rendering with mocked database responses. Dashboard rendering
tests do not replace browser acceptance or real database integration tests.

## Stop services

```bash
docker compose -f compose.yaml -f compose.dashboard.yaml down
```

The named PostgreSQL volume is retained. Do not add `-v` unless you intend
to delete the database volume.

## Current limits

- Dashboard filters currently use FIPS and commodity codes.
- CFS categories include overlapping aggregate and component categories;
  they must not be summed as mutually exclusive modes.
- No real-time prediction endpoint is provided.
- Direct dependency versions are pinned; transitive dependencies are not
  yet fully locked.
- The CI suite tests Python code and database integration; it does not
  currently build the application image.
- Cross-platform offline images and clean-environment acceptance are pending.
