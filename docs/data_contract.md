# Data contract

Status: bootstrap interface; source mappings and implementation are pending.
Canonical names below are not verified ZIP headers.

## Sources and scope

| Dataset | Raw input | Official source | Purpose |
| --- | --- | --- | --- |
| FAF6 | `data/raw/FAF6.0_State.zip` | [BTS FAF portal](https://www.bts.gov/faf) | Primary analytics and ML data |
| CFS GAS01 | `data/raw/CF2200A01.zip` | [2022 Census CFS ZIP](https://www2.census.gov/programs-surveys/cfs/data/2022/CF2200A01.zip) | Supplementary state-level transport-mode statistics |

FAF uses **2022**, **`trade_type=1`** (U.S. domestic trade), and **origin state
different from destination state**. A must inspect both official ZIPs and record
actual headers, units, code dictionaries, and field mappings before loading data.
Verify the source encoding of domestic trade and map it to the canonical filter.

CFS is loaded and displayed separately. Preserve its original statistical scope,
units, and suppression flags. Do not silently convert suppressed values to zero
or merge CFS observations into FAF flows or labels. Document the actual suppression
codes and retained-flag representation after inspection.

## Warehouse and dashboard interfaces

| Purpose | PostgreSQL relation |
| --- | --- |
| FAF fact table | `warehouse.fact_faf_flow` |
| CFS fact table | `warehouse.fact_cfs_state_mode` |
| Dashboard FAF interface | `analytics.faf_mode_flows` |
| Dashboard CFS interface | `analytics.cfs_state_mode` |

A implements export logic; C's Prefect flow calls it to produce
`artifacts/faf_mode_flows.parquet`, aligned with `analytics.faf_mode_flows`.
Function entry points, SQL definitions, and the CFS column contract remain to be
agreed after source inspection.

The FAF export has exactly these six columns, aggregated to year / directed state
pair / commodity group / mode grain:

| Column | Canonical type | Meaning |
| --- | --- | --- |
| `year` | Integer | 2022 |
| `origin_fips` | String | Two-character origin state FIPS; preserve leading zeros |
| `destination_fips` | String | Two-character destination state FIPS; preserve leading zeros |
| `sctg2` | String | Two-character commodity code; preserve leading zeros |
| `mode_code` | String | FAF mode code mapped from the verified source dictionary |
| `tonnage_thousand_tons` | Numeric | Nonnegative tonnage in thousands of tons; verify source units and convert explicitly if needed |

## ML labels, splits, and artifacts

B reads `artifacts/faf_mode_flows.parquet`. Within each year, directed state pair,
and `sctg2` group, sum tonnage by mode. The label is the unique highest-tonnage
mode. Its share is its tonnage divided by total tonnage across all modes.

Record group keys and exclusion reasons, then exclude highest-tonnage ties,
groups dominated by **Other and Unknown**, and zero-total-tonnage groups. Resolve
the Other and Unknown code from the inspected source dictionary. The exclusion
audit implementation is pending.

Split by **undirected state pair**, using the sorted origin/destination FIPS
tuple as the group key. All observations for the same pair, including reverse
direction and all commodities, must remain in the same partition across training,
validation, and holdout. B will define split proportions and seed and test these
invariants before comparing four models.

B outputs the following files, which the dashboard reads:

- `artifacts/ml/metrics.json`
- `artifacts/ml/confusion_matrix.csv`
- `artifacts/ml/holdout_predictions.csv`

B and C must agree on result schemas before integration. Model choices, training,
evaluation, and result production have not been implemented.

## Synthetic fixture

`tests/fixtures/faf_mode_flows_sample.csv` is **synthetic test data**, not official
FAF or CFS observations. It uses the six-column contract without CSV comment rows.

- NC `37` → VA `51`, SCTG2 `02`: mode `1` = 12 thousand tons, mode `2` = 4 thousand tons. Expected label: mode `1`; share: `12 / (12 + 4) = 75%`.
- VA `51` → NC `37`, SCTG2 `02`: mode `1` = 3 and mode `2` = 9 thousand tons. It must share a split group with NC → VA.
- NY `36` → NJ `34`, SCTG2 `02`: modes `1` and `2` each have 5 thousand tons. Record and exclude this top-tonnage tie.

B should extend tests to Other and Unknown dominance and zero-tonnage groups
after verifying the source mode dictionary.

## Runtime plan

Planned Compose services: `db`, `pipeline`, and `dashboard`. Runtime defaults to
local snapshots rather than live downloads. Raw data, intermediate data,
artifacts, and offline image archives remain untracked. This skeleton contains
no Compose services, pipeline, training, or dashboard implementation.
