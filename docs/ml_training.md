# Freight mode training and comparison

## Run locally

The project `.venv` was verified with Python 3.11.9, PyArrow 26.0.1, and
scikit-learn 1.9.1. These are the tested local versions, not a team dependency
lock. No team dependency file was changed. The majority baseline needs PyArrow;
`--models all` additionally needs scikit-learn. Both are installed in the ignored
project environment.

Run from the repository root in PowerShell:

```powershell
.\.venv\Scripts\python.exe tests/make_synthetic_faf_parquet.py --output artifacts/synthetic/faf_mode_flows.parquet

# Existing command remains valid: default model is majority_class.
.\.venv\Scripts\python.exe -m freight.ml.train --input artifacts/synthetic/faf_mode_flows.parquet --seed 17 --holdout-fraction 0.2 --data-kind synthetic --other-unknown-mode-codes TEST_UNKNOWN

# Explicitly compare all four models on one shared split.
.\.venv\Scripts\python.exe -m freight.ml.train --input artifacts/synthetic/faf_mode_flows.parquet --seed 17 --holdout-fraction 0.2 --data-kind synthetic --models all --other-unknown-mode-codes TEST_UNKNOWN

# Validated official FAF export; code 7 is Other and Unknown.
.\.venv\Scripts\python.exe -m freight.ml.train --input artifacts/faf_mode_flows.parquet --data-kind official --models all --seed 17 --holdout-fraction 0.2 --other-unknown-mode-codes 7

.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_ml_*.py" -v
```

Synthetic runs default to `artifacts/ml-synthetic/`; official runs default to
`artifacts/ml/`. `--output-dir` overrides either location, including in the Python
API. Each run writes the same three filenames there, replacing previous
results. Tests use temporary directories, including a temporary working directory
for default-directory CLI checks, so they preserve repository demonstration files.
Generated Parquet, results, and `.venv` remain outside Git.

`TEST_UNKNOWN` is a synthetic test code. `--other-unknown-mode-codes` is required;
an explicit empty list disables that exclusion for synthetic testing only. The
shared six-row CSV has only one valid state pair and cannot support this split.
The multi-pair generator is the supported smoke-test input.

## Shared labeling and splitting

The CLI reads exactly the six columns in [the data contract](data_contract.md),
validates Arrow types and nulls, checks 2022/interstate scope, and reuses
`build_mode_labels`. Labels remain directional. Unique dominant modes are kept;
zero-total, tied-top, and configured Other and Unknown dominant groups are
recorded with their keys and reasons and excluded before splitting.

`split_labels` sorts unique undirected state pairs, shuffles them with a local
seeded RNG, and allocates `ceil(pair_count * holdout_fraction)` pairs to holdout.
The fraction is interpreted through its decimal spelling, so 50 pairs at 0.14
produce 7 holdout pairs. Both directions and every commodity for a pair stay in
one partition. The existing overlap check runs before the split is returned.
Fewer than two valid pairs, invalid parameters, or an empty training partition
raise clear errors. All four models reuse this one split; no per-model split or
holdout-based seed search occurs.

## Models and features

| Output model key | Behavior |
| --- | --- |
| `majority_class` | Predict the most frequent training label; ties use lexicographic mode-code order. Uses no features. |
| `logistic_regression` | Logistic Regression with `max_iter=1000` and the supplied random seed. |
| `decision_tree` | Decision Tree classifier with the supplied random seed. |
| `random_forest` | Random Forest with 100 trees, `n_jobs=1`, and the supplied random seed. |

Only `origin_fips`, `destination_fips`, and `sctg2` are classifier features. Each
classifier has a separate OneHotEncoder pipeline fitted only on training records,
with `handle_unknown="ignore"` for unseen holdout categories. Year, tonnage, mode
labels, and dominant-mode shares are not features. Other estimator parameters use
the defaults of the recorded scikit-learn version.

`--models all` rejects a training partition with fewer than two target classes,
even if holdout contains another class. The original baseline can still run on a
single training class. Splitting is not stratified and does not guarantee class
coverage. A fixed seed reproduces model predictions in the tested environment;
each invocation receives a new run ID.

## Current output schema: draft pending Shenghuan/C confirmation

All three files have `schema_version=0.1-draft`,
`schema_status=pending_b_c_confirmation`, the selected `data_kind` (`synthetic`
or `official`), and the same
`run_id`. Existing principal fields are retained; the multi-model CSVs use long
format with a `model` column. Filenames below are relative to the selected output directory.

| File | Fields / structure |
| --- | --- |
| `metrics.json` | Common metadata; `input_path`, `input_sha256`, `seed`, `holdout_fraction`, `split_method`, `other_unknown_mode_codes`, `features`, `class_labels`, `counts`, `state_pairs`, `exclusions`, `models`, `metric_policy`, `majority_tie_break`, `package_versions`. |
| `confusion_matrix.csv` | `schema_version`, `schema_status`, `run_id`, `data_kind`, `model`, `true_mode_code`, `predicted_mode_code`, `count`. Every model has every class-pair cell, including zero counts. |
| `holdout_predictions.csv` | `schema_version`, `schema_status`, `run_id`, `data_kind`, `model`, `year`, `origin_fips`, `destination_fips`, `sctg2`, `pair_fips_low`, `pair_fips_high`, `true_mode_code`, `predicted_mode_code`, `dominant_mode_share`. Each model covers exactly the same directed holdout observations. |

`models` is keyed by the names above. Each entry has `accuracy`, `macro_f1`,
`balanced_accuracy`, `holdout_support` (true holdout count per string mode code),
and `features`. The majority entry also retains `predicted_mode_code`. Top-level
`features` is empty for baseline-only runs and lists the three feature names for
four-model runs; the majority model's own feature list remains empty.

`counts` includes input rows, retained labels, exclusions by reason, train/holdout
rows, and train/holdout pair counts. `state_pairs` lists the pairs in each
partition. `exclusions` retains group keys and reasons. `package_versions`
records Python/PyArrow and, for four-model runs, `scikit_learn`.

Metric definitions:

- Accuracy: correct predictions divided by holdout observations, without tonnage weighting.
- Macro F1: arithmetic mean of per-class F1 over `class_labels`, the union of training and holdout labels. An undefined F1 is zero, including classes absent from holdout and predictions.
- Balanced accuracy: mean recall over classes actually present in holdout; classes with zero holdout support are omitted from this mean.
- `holdout_support`: true holdout sample count for every class in `class_labels`, including zeros.

Consumers must read FIPS, SCTG2, and mode fields as strings to retain leading
zeros. Prediction identity is `run_id + model + year + origin_fips +
destination_fips + sctg2`; `model` distinguishes the four predictions for an
observation. C should confirm names, metric policy, common metadata, long-table
keys, exclusion representation, and directory routing before integration.

## Synthetic verification and official-data boundary

The smoke input has 66 rows. Label filtering leaves 30 observations across five
valid undirected pairs and records three excluded groups. Seed 17 with holdout
fraction 0.2 produces four training pairs / 24 labels and one holdout pair / six
labels. Four-model output contains 24 prediction rows and 16 confusion cells.
These synthetic scores validate plumbing only and do not establish real freight
prediction performance.

Official mode is now enabled for the validated A-delivered export. It refuses
Parquet whose Arrow schema metadata explicitly sets `data_kind` to `synthetic`
(case/whitespace normalized), before training or result writing. Missing metadata
is allowed because A's real export has no data-kind marker. Absence of a marker
does not independently prove provenance: verify each replacement input and keep
its hash. Temporary official-format test fixtures are fabricated solely to test
these interfaces; they are not real FAF performance evidence.

A's [source mapping](source_mapping.md) identifies mode string `"7"` as Other and
Unknown. `freight/transform.py:clean_faf` filters `trade_type == 1` and different
origin/destination states, sets year 2022 and maps `tons_2022` directly to the
canonical tonnage field. [BTS FAF documentation](https://www.bts.gov/faf) specifies
FAF6 weight in thousands of tons, so this mapping requires no tonnage rescaling.
`freight/warehouse.py` loads the processed snapshot, `sql/schema.sql` exposes the
six-column analytics view, and `freight/export.py` exports its 2022 rows without
further scaling. The six-column file cannot independently prove domestic trade
scope; that check rests on review of this upstream code and A's mapping. Raw ZIPs
were not present locally for a fresh raw-to-export replay during B's validation.

New inputs must still satisfy the six-column contract and verified units/codes.
Numeric codes or source-specific representations need correction in A's export
or adapter; the ML reader does not guess leading zeros or units. Dashboard
integration, acceptance of draft result fields, and team dependency alignment
remain later work.

## Official input validation and evaluation (2026-12-01)

Before editing the training code, B validated A's actual
`artifacts/faf_mode_flows.parquet` against SHA-256
`6d5f309882f70e83a551c303e4f031281c0ec6cc8c5c257fb6b2da8d9defb79e`.
The hash matched exactly. There are 149,086 rows and exactly six columns:

| Column | Actual Arrow type | Null count |
| --- | --- | --- |
| `year` | `int64` | 0 |
| `origin_fips` | `large_string` | 0 |
| `destination_fips` | `large_string` | 0 |
| `sctg2` | `large_string` | 0 |
| `mode_code` | `large_string` | 0 |
| `tonnage_thousand_tons` | `double` | 0 |

Every row is 2022 and interstate. All FIPS/SCTG2 values match two ASCII digits;
mode codes remain strings. All tonnage is finite and nonnegative. The complete
business key `(year, origin_fips, destination_fips, sctg2, mode_code)` has zero
duplicate groups, zero duplicate rows and zero excess rows. No records were
modified or deduplicated. The Arrow schema has no explicit data-kind metadata.

| Raw mode code | Row count |
| --- | ---: |
| `1` | 59,502 |
| `2` | 5,583 |
| `3` | 255 |
| `4` | 13,928 |
| `5` | 55,026 |
| `6` | 664 |
| `7` | 14,128 |

Using explicit Other and Unknown code `7` yields 68,521 valid directional
state-pair/commodity labels out of 69,072 groups. Exclusions: 549 Other and
Unknown dominant groups, 2 highest-tonnage ties, and 0 zero-total groups. Seed 17
and holdout fraction 0.2 yield 1,020 training pairs / 55,063 observations and
255 holdout pairs / 13,458 observations, with no pair overlap. No split tuning
or rare-class resampling was applied.

| Label mode code | Training support | Holdout support (each model) |
| --- | ---: | ---: |
| `1` | 38,134 | 8,977 |
| `2` | 1,620 | 412 |
| `3` | 73 | 26 |
| `4` | 545 | 142 |
| `5` | 14,242 | 3,801 |
| `6` | 449 | 100 |

No valid class is absent on either side. Code `3` is rare (73 training / 26
holdout observations); retain that limitation when interpreting macro metrics.

The full-data command above was actually run with the project `.venv`, seed 17,
holdout 0.2, `--models all`, and explicit `--other-unknown-mode-codes 7`.

| Model | Accuracy | Macro F1 | Balanced accuracy |
| --- | ---: | ---: | ---: |
| `majority_class` | 0.6670381929 | 0.1333779065 | 0.1666666667 |
| `logistic_regression` | 0.7602169713 | 0.4067995581 | 0.3703218503 |
| `decision_tree` | 0.7719572002 | 0.5179912860 | 0.4543015999 |
| `random_forest` | 0.7811710507 | 0.5043437569 | 0.4345526599 |

All models cover exactly the same ordered 13,458 holdout keys and true labels.
`artifacts/ml/holdout_predictions.csv` contains 53,832 rows;
`artifacts/ml/confusion_matrix.csv` contains 144 cells. These files and
`artifacts/ml/metrics.json` share `run_id=7dd574afa83f413881c392a6272effec` and
`data_kind=official`. Predictions, shares and pair membership were checked against
fresh labels from the input; all three metrics were independently recomputed
with scikit-learn and confusion cells checked against prediction counts.

Two Random Forest errors, using CSV line numbers including the header:

| CSV line | Year / origin / destination / SCTG2 | True mode | Predicted mode | True dominant share |
| --- | --- | --- | --- | ---: |
| 40382 | `2022 / 01 / 04 / 13` | `5` | `1` | 1.0 |
| 40427 | `2022 / 01 / 18 / 32` | `2` | `1` | 0.6862321516691455 |

For the first group the input contains mode `5` at 0.001044 thousand tons. For
the second, the three input modes are `2`: 623.932176, `1`: 264.19952, and `5`:
21.082736 thousand tons; they reproduce the recorded dominant mode and share.
These are observed errors, not causal explanations for the classifiers' choices.

The input and output audit reports remain ignored at
`artifacts/ml-official-input-validation.json` and
`artifacts/ml-official-output-validation.json`. Regression tests use temporary
fabricated data, while this section records the actual official-file run.
