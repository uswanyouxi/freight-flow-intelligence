# Architecture and engineering principles

## Data flow

```mermaid
flowchart TD
    Z["Local official FAF and CFS ZIPs"] --> P["Prefect flow"]
    P --> T["Polars transformations"]
    T --> W["PostgreSQL warehouse"]
    W --> V["Analytics views"]
    V --> E["FAF Parquet export"]
    E --> M["Four-model training"]
    M --> R["Metrics and prediction files"]
    V --> D["Streamlit dashboard"]
    R --> D
```

FAF and CFS are transformed and stored separately.
Training is a separate command after the default Prefect flow exports Parquet.

## Runtime

- `db`: PostgreSQL 17.7 with a health check and persistent named volume.
- `pipeline`: one-shot command using the application image.
- `dashboard`: the same application image with a Streamlit command.
- Raw ZIPs are mounted read-only into the pipeline.
- Generated data and artifacts persist on the host.
- Dashboard artifacts are mounted read-only.
- Host bindings: PostgreSQL `127.0.0.1:5433`; dashboard `127.0.0.1:8502`.
- Dashboard configuration is added through `compose.dashboard.yaml`.

## Engineering principles

| Principle | Implementation and evidence | Limit |
| --- | --- | --- |
| Scalability | Polars transformations and PostgreSQL COPY loading in `freight/transform.py` and `freight/warehouse.py` | Current transformations and export materialize data in memory; distributed processing is not implemented |
| Modularity | Separate transformation, warehouse, export, orchestration, ML, and dashboard modules | Some entry points use fixed relative paths |
| Reusability | Prefect calls A's existing functions; B consumes the shared six-column Parquet | Snapshot scope is currently fixed to 2022 |
| Observability | Named Prefect tasks log status, loaded/exported counts, and phase durations | No persistent Prefect server or external monitoring service is configured |
| Data governance | Source hashes and units documented; separate CFS flags; string codes; model input hashes and run IDs | Contract and model schema still contain draft status |
| Reliability | Transactional loading, repeat-load test, rollback test, export row-count check, atomic Parquet replacement, CI | No scheduled execution, backup restoration test, or automatic recovery policy |
| Efficiency | Early scope filtering, PostgreSQL COPY, one exported model input reused across models | No performance benchmark or large-scale optimization claim |
| Security | Ignored `.env`, excluded Docker secrets, local host bindings, restricted dashboard login, read-only mounts | Pipeline uses the PostgreSQL bootstrap account; production hardening remains outside current implementation |

## Validation boundaries

- Official data was manually run through Docker, Prefect, warehouse loading,
  export, four-model training, and dashboard display.
- Automated pipeline tests use fabricated ZIPs and a dedicated test database.
- Rollback testing forces a CFS primary-key violation after FAF loading and
  compares both fact tables with their pre-load contents.
- AppTest uses mocked database responses and fabricated model files.
- Cross-platform offline reproduction remains pending.
