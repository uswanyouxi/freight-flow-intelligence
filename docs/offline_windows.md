# Windows amd64 offline reproduction

## Prepare before disconnecting

Docker Desktop must already be installed, running, and using Linux containers.

Obtain:
- The repository containing compose.offline.yaml.
- freight-images-amd64.tar and its SHA-256 file.
- images.txt and source-commit.txt.
- The two official ZIP snapshots.

Place the official ZIPs at:
- data/raw/FAF6.0_State.zip
- data/raw/CF2200A01.zip

Run all commands in PowerShell from the repository root.
Do not reuse another team member's .env or database volume.

## Verify and import

```powershell
Get-FileHash .\freight-images-amd64.tar -Algorithm SHA256
```

Compare with the supplied SHA-256 value, then import:

```powershell
docker image load -i .\freight-images-amd64.tar
docker image inspect freight-app:amd64-compat freight-postgres:17.7-amd64 --format '{{.RepoTags}} {{.Os}}/{{.Architecture}}'
```

Both images must be linux/amd64.

Create data/raw, data/processed, and artifacts if needed.
Copy .env.example to .env, then fill in two separate passwords using
letters and numbers for POSTGRES_PASSWORD and DASHBOARD_PASSWORD.
Leave optional URL entries blank.

## Run the pipeline

```powershell
docker compose -p freight-offline -f compose.offline.yaml config --quiet
docker compose -p freight-offline -f compose.offline.yaml up -d --pull never --no-build --wait db
docker compose -p freight-offline -f compose.offline.yaml run --rm --pull never pipeline
```

Expected: 149086 FAF rows and 857 CFS rows.

## Train models

```powershell
docker compose -p freight-offline -f compose.offline.yaml run --rm --pull never pipeline python -m freight.ml.train --input artifacts/faf_mode_flows.parquet --output-dir artifacts/ml --data-kind official --models all --seed 17 --holdout-fraction 0.2 --other-unknown-mode-codes 7
```

## Initialize dashboard login

Read the DASHBOARD_PASSWORD entry from the local .env and pass it
temporarily to the setup container:

```powershell
$line = Get-Content .env | Where-Object { $_ -match '^DASHBOARD_PASSWORD=' }
$env:DASHBOARD_PASSWORD = ($line -split '=', 2)[1].Trim()
docker compose -p freight-offline -f compose.offline.yaml run --rm --pull never -e DASHBOARD_PASSWORD pipeline python -m freight.setup_dashboard
Remove-Item Env:DASHBOARD_PASSWORD
```

Expected: both views readable; fact-table INSERT denied.

## Start dashboard

```powershell
docker compose -p freight-offline -f compose.offline.yaml up -d --pull never --no-build dashboard
```

Open http://127.0.0.1:8502.
If the port is occupied, change only the host port in compose.offline.yaml.

Check:
- FAF origin, destination, and commodity filters.
- CFS statistics and suppression flags.
- Four model scores, model selection, and prediction examples.

## Record acceptance

Repeat pipeline loading and verify counts do not increase.
For offline acceptance, disconnect external network access after preparation
while leaving Docker Desktop running, then execute the workflow.

Return the OS/architecture, source commit, image IDs, run ID, row counts,
model results, screenshots, and any errors.
Windows/offline acceptance remains pending until this is actually performed.

## Stop

```powershell
docker compose -p freight-offline -f compose.offline.yaml down
```

This retains the database volume.
