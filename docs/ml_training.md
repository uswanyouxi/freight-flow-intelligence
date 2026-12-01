# Synthetic freight mode training and comparison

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

.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_ml_*.py" -v
```

Both commands default to `artifacts/ml-synthetic/`; `--output-dir` overrides that
location. Each run writes the same three filenames there, replacing previous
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
`schema_status=pending_b_c_confirmation`, `data_kind=synthetic`, and the same
`run_id`. Existing principal fields are retained; the multi-model CSVs use long
format with a `model` column. Paths below are relative to `artifacts/ml-synthetic/`.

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

Official runs remain disabled in both the CLI and training function. Before
that restriction is changed, A must verify the exact six columns and Arrow types,
two-digit string FIPS/SCTG2, string mode codes, nonnegative tonnage in thousands
of tons, and the official Other and Unknown code mapping. A must also guarantee
upstream `trade_type=1`; the six-column export cannot independently verify it.

For a compliant export, the existing reader/label/split/model logic can be reused
with another input path and verified code configuration. Numeric codes or other
source-specific representations need correction in A's export/adapter, and unit
conversion belongs upstream. Numeric validation cannot detect incorrect units.
Official activation itself still requires code and tests for accepted data kind,
truthful output metadata, and appropriate output-directory routing. Do not label
real data as synthetic to bypass this restriction. Real training, dashboard
integration, and team dependency alignment remain later work.
