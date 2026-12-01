# ML round 2: state-pair splitting and training proposal

## Implemented split

`freight.ml.splitting.split_labels(labels, seed=17, holdout_fraction=0.2)`
accepts the valid `ModeLabel` records returned by `build_mode_labels` and returns
a `LabelSplit` with `train` and `holdout` tuples. Labels retain their directed
group keys. Their undirected state-pair keys determine the partition, across all
commodities and both directions.

The algorithm sorts unique state pairs, shuffles them with a local seeded RNG,
and allocates `ceil(pair_count * holdout_fraction)` pairs to holdout. Sorting
input records also makes the output independent of input row order. It calls
the existing `assert_no_state_pair_overlap` before returning. It rejects fewer
than two valid pairs, invalid parameters, and fractions that leave no training
pairs. It does not stratify by mode or guarantee class coverage. A later trainer
must reject single-class training data clearly instead of repeatedly changing
the seed based on holdout results.

The shared CSV has only one valid undirected pair after label exclusions; it is
tested for that error, not used for a complete training split. Multi-pair tests
are synthetic and make no claims about real FAF model performance.

## Local dependency check (2026-11-30)

| Interpreter checked | scikit-learn | Parquet-related packages |
| --- | --- | --- |
| Python 3.11.9 (`py -3.11`, outside sandbox) | Missing (`sklearn` import fails) | PyArrow 26.0.0 and pandas 3.0.6 import successfully; fastparquet and Polars missing |
| Existing Python 3.10.7 | Missing | PyArrow, fastparquet, pandas, and Polars missing |

No packages were installed and no team dependency files were changed. Coordinate
with C to choose the shared environment and scikit-learn version. PyArrow already
provides a potential Parquet reader in Python 3.11; neither fastparquet nor Polars
is required if that reader is chosen. `python -m freight.ml.train` is **not yet
implemented**, and no metrics or predictions were produced in this round.

## Proposed training behavior (pending implementation)

Read the six-column Parquet contract, preserve code strings, verify 2022 and
interstate scope, and reuse label construction with explicit Other and Unknown
configuration. A must verify official codes before any official-data run.
Compare a majority-class baseline and Logistic Regression using exactly the same
train/holdout assignment. Use only `origin_fips`, `destination_fips`, and `sctg2`
as categorical features; fit encoding on training records only and handle unseen
holdout categories. Do not use tonnage, label share, or mode as features.

Test this path with multiple synthetic pairs and mark every synthetic result
explicitly. Broader model comparison and dashboard integration remain future work.

## Proposed output fields for Shenghuan and C to confirm

These are draft schemas, not an update to the agreed shared contract. The output
paths below are relative to `artifacts/ml/`. Do not treat these fields as shipped.

| File | Suggested fields / structure |
| --- | --- |
| `metrics.json` | `schema_version`, `run_id`, `data_kind` (`synthetic` or `official`), `input_path`, `input_sha256`, `seed`, `holdout_fraction`, `split_method`, `other_unknown_mode_codes`, `features`, `class_labels`, `counts` (input rows, valid labels, exclusions by reason, train/holdout rows and pairs), `models` keyed by model name with accuracy and macro F1, `package_versions` |
| `confusion_matrix.csv` | Long format: `schema_version`, `run_id`, `data_kind`, `model`, `true_mode_code`, `predicted_mode_code`, `count`; same explicit class-label ordering for both models, including zero-count cells |
| `holdout_predictions.csv` | `schema_version`, `run_id`, `data_kind`, `model`, `year`, `origin_fips`, `destination_fips`, `sctg2`, `pair_fips_low`, `pair_fips_high`, `true_mode_code`, `predicted_mode_code`, `dominant_mode_share`; one row per model per holdout observation |

FIPS, SCTG2, and mode fields remain strings. Consumers must supply string types
when reading CSVs to retain leading zeros. Predictions from both models should
contain identical holdout observation keys. Record the union of relevant classes
and metric zero-division policy, and retain group-level exclusion keys/reasons in
an audit artifact whose path/schema is still to be agreed. `data_kind=synthetic`
must appear in all synthetic outputs; those results are test evidence only.
