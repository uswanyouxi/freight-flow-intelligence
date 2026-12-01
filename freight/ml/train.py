"""FAF baseline and four-model CLI; output schemas await B/C confirmation."""

import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import platform
from uuid import uuid4

from freight.ml.labels import build_mode_labels
from freight.ml.splitting import split_labels

MODEL = "majority_class"
FEATURES = ("origin_fips", "destination_fips", "sctg2")
ALL_MODELS = (MODEL, "logistic_regression", "decision_tree", "random_forest")
SCHEMA_VERSION = "0.1-draft"
SCHEMA_STATUS = "pending_b_c_confirmation"
COLUMNS = (
    "year", "origin_fips", "destination_fips", "sctg2", "mode_code",
    "tonnage_thousand_tons",
)


def read_faf_parquet(path: Path, *, data_kind: str | None = None) -> list[dict]:
    """Validate Arrow types and values without coercing codes or suppressed data."""
    import pyarrow as pa
    import pyarrow.parquet as pq

    table = pq.read_table(path)
    marker = (table.schema.metadata or {}).get(b"data_kind", b"").decode("utf-8", errors="replace")
    if data_kind == "official" and marker.strip().lower() == "synthetic":
        raise ValueError("Official mode refuses Parquet explicitly marked synthetic")
    if len(table.column_names) != len(COLUMNS) or set(table.column_names) != set(COLUMNS):
        missing = sorted(set(COLUMNS) - set(table.column_names))
        extra = sorted(set(table.column_names) - set(COLUMNS))
        raise ValueError(f"Expected exactly six contract columns; missing={missing}, extra={extra}")
    for name in COLUMNS:
        column = table[name]
        dtype = column.type
        if name == "year":
            valid = pa.types.is_integer(dtype)
        elif name == "tonnage_thousand_tons":
            valid = (pa.types.is_integer(dtype) or pa.types.is_floating(dtype)
                     or pa.types.is_decimal(dtype))
        else:
            valid = pa.types.is_string(dtype) or pa.types.is_large_string(dtype)
        if not valid:
            raise ValueError(f"Invalid type for {name}: {dtype}; expected "
                             + ("integer" if name == "year" else
                                "numeric" if name == "tonnage_thousand_tons" else "string"))
        if column.null_count:
            raise ValueError(f"Null values are not allowed in {name}")
    rows = table.to_pylist()
    for index, row in enumerate(rows):
        if row["year"] != 2022:
            raise ValueError(f"Row {index}: expected year 2022")
        if row["origin_fips"] == row["destination_fips"]:
            raise ValueError(f"Row {index}: expected interstate flow")
    return rows


def majority_mode(labels) -> str:
    """Fit on training label counts only; break count ties lexicographically."""
    counts = Counter(label.mode_code for label in labels)
    if not counts:
        raise ValueError("Cannot fit the majority baseline on an empty training set")
    return min(counts, key=lambda mode: (-counts[mode], mode))


def make_model_pipelines(seed: int) -> dict:
    """Each estimator gets a train-fitted encoder that ignores unseen categories."""
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import OneHotEncoder
    from sklearn.tree import DecisionTreeClassifier

    estimators = dict(
        logistic_regression=LogisticRegression(max_iter=1000, random_state=seed),
        decision_tree=DecisionTreeClassifier(random_state=seed),
        random_forest=RandomForestClassifier(n_estimators=100, random_state=seed, n_jobs=1),
    )
    return {name: make_pipeline(OneHotEncoder(handle_unknown="ignore"), estimator)
            for name, estimator in estimators.items()}


def feature_rows(labels) -> list[list[str]]:
    """Only the three approved categorical inputs; never tonnage or target/share."""
    return [[getattr(label.group_key, field) for field in FEATURES] for label in labels]


def evaluate_predictions(true_codes, predicted_codes, classes):
    """Shared scoring; balanced accuracy averages recall over observed holdout classes."""
    if not true_codes or len(true_codes) != len(predicted_codes):
        raise ValueError("Evaluation requires equal, nonempty truth and prediction lists")
    matrix = Counter(zip(true_codes, predicted_codes))
    support = {mode: true_codes.count(mode) for mode in classes}
    f1s, recalls = [], []
    for mode in classes:
        tp = matrix[mode, mode]
        actual = support[mode]
        predicted = sum(matrix[other, mode] for other in classes)
        f1s.append(2 * tp / (actual + predicted) if actual + predicted else 0.0)
        if actual:
            recalls.append(tp / actual)
    return dict(
        accuracy=sum(true == predicted for true, predicted in zip(true_codes, predicted_codes)) / len(true_codes),
        macro_f1=sum(f1s) / len(f1s), balanced_accuracy=sum(recalls) / len(recalls),
        holdout_support=support,
    ), matrix


def _write_csv(path, rows, fields):
    with path.open("w", encoding="utf-8", newline="") as destination:
        writer = csv.DictWriter(destination, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def default_output_dir(data_kind: str) -> Path:
    if data_kind not in ("synthetic", "official"):
        raise ValueError("data_kind must be synthetic or official")
    return Path("artifacts/ml" if data_kind == "official" else "artifacts/ml-synthetic")


def train_models(
    input_path: Path, output_dir: Path | None = None, *,
    seed: int, holdout_fraction: float, other_unknown_mode_codes, data_kind: str,
    models: str = "baseline",
) -> dict:
    """Read, label and split once, then evaluate every selected model on that split."""
    default_dir = default_output_dir(data_kind)
    if models not in ("baseline", "all"):
        raise ValueError("models must be baseline or all")
    input_path = Path(input_path)
    output_dir = default_dir if output_dir is None else Path(output_dir)
    official_codes_error = (
        "Official 2022 FAF6 requires other_unknown_mode_codes to be exactly {'7'}; "
        "pass --other-unknown-mode-codes 7"
    )
    if isinstance(other_unknown_mode_codes, str):
        if data_kind == "official":
            raise ValueError(official_codes_error)
        raise ValueError("Pass a collection of Other and Unknown codes, not a string")
    try:
        unknown_codes = tuple(other_unknown_mode_codes)
    except TypeError:
        if data_kind == "official":
            raise ValueError(official_codes_error) from None
        raise
    if data_kind == "official" and (
        any(not isinstance(code, str) for code in unknown_codes) or set(unknown_codes) != {"7"}
    ):
        raise ValueError(official_codes_error)
    rows = read_faf_parquet(input_path, data_kind=data_kind)
    result = build_mode_labels(rows, other_unknown_mode_codes=unknown_codes)
    split = split_labels(result.labels, seed=seed, holdout_fraction=holdout_fraction)
    if models == "all" and len({label.mode_code for label in split.train}) < 2:
        raise ValueError("Four-model training requires at least 2 training classes after label filtering and state-pair splitting")
    prediction = majority_mode(split.train)
    classes = sorted({label.mode_code for label in result.labels})
    model_predictions = {MODEL: [prediction] * len(split.holdout)}
    model_details = {MODEL: dict(predicted_mode_code=prediction, features=[])}
    if models == "all":
        train_features, holdout_features = feature_rows(split.train), feature_rows(split.holdout)
        train_targets = [label.mode_code for label in split.train]
        for name, pipeline in make_model_pipelines(seed).items():
            pipeline.fit(train_features, train_targets)
            model_predictions[name] = pipeline.predict(holdout_features).tolist()
            model_details[name] = dict(features=list(FEATURES))
    common = dict(schema_version=SCHEMA_VERSION, schema_status=SCHEMA_STATUS,
                  run_id=uuid4().hex, data_kind=data_kind)
    import pyarrow as pa

    versions = dict(python=platform.python_version(), pyarrow=pa.__version__)
    if models == "all":
        import sklearn
        versions["scikit_learn"] = sklearn.__version__
    scores, matrices = {}, {}
    true_codes = [label.mode_code for label in split.holdout]
    for name, predicted in model_predictions.items():
        score, matrix = evaluate_predictions(true_codes, predicted, classes)
        scores[name] = dict(**model_details[name], **score)
        matrices[name] = matrix

    metrics = dict(
        **common,
        input_path=str(input_path), input_sha256=hashlib.sha256(input_path.read_bytes()).hexdigest(),
        seed=seed, holdout_fraction=holdout_fraction, split_method="undirected_state_pair",
        other_unknown_mode_codes=sorted(set(unknown_codes)),
        features=list(FEATURES) if models == "all" else [], class_labels=classes,
        counts=dict(input_rows=len(rows), valid_labels=len(result.labels),
                    exclusions_by_reason=dict(Counter(item.reason for item in result.exclusions)),
                    train_rows=len(split.train), holdout_rows=len(split.holdout),
                    train_pairs=len({item.state_pair for item in split.train}),
                    holdout_pairs=len({item.state_pair for item in split.holdout})),
        state_pairs=dict(train=sorted({item.state_pair for item in split.train}),
                         holdout=sorted({item.state_pair for item in split.holdout})),
        exclusions=[dict(**item.group_key._asdict(), reason=item.reason) for item in result.exclusions],
        models=scores,
        metric_policy=dict(class_labels="union_of_train_and_holdout_labels", zero_division=0,
                           balanced_accuracy="mean_recall_over_classes_present_in_holdout"),
        majority_tie_break="lexicographic_mode_code", package_versions=versions,
    )
    confusion = [dict(**common, model=name, true_mode_code=true,
                      predicted_mode_code=predicted, count=matrix[true, predicted])
                 for name, matrix in matrices.items() for true in classes for predicted in classes]
    predictions = [dict(
        **common, model=name, **label.group_key._asdict(),
        pair_fips_low=label.state_pair[0], pair_fips_high=label.state_pair[1],
        true_mode_code=label.mode_code, predicted_mode_code=predicted,
        dominant_mode_share=label.share,
    ) for name, predicted_codes in model_predictions.items()
      for label, predicted in zip(split.holdout, predicted_codes)]
    output_dir.mkdir(parents=True, exist_ok=True)
    with (output_dir / "metrics.json").open("w", encoding="utf-8") as destination:
        json.dump(metrics, destination, indent=2, allow_nan=False)
        destination.write("\n")
    _write_csv(output_dir / "confusion_matrix.csv", confusion, list(confusion[0]))
    _write_csv(output_dir / "holdout_predictions.csv", predictions, list(predictions[0]))
    return metrics


def train_baseline(
    input_path: Path, output_dir: Path | None = None, *,
    seed: int, holdout_fraction: float, other_unknown_mode_codes, data_kind: str,
) -> dict:
    """Backward-compatible baseline API; scikit-learn is not required."""
    return train_models(input_path, output_dir, seed=seed, holdout_fraction=holdout_fraction,
                        other_unknown_mode_codes=other_unknown_mode_codes, data_kind=data_kind)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path,
                        help="Default: artifacts/ml for official; artifacts/ml-synthetic for synthetic")
    parser.add_argument("--models", choices=("baseline", "all"), default="baseline",
                        help="Default: majority baseline; all: compare four models on the same split")
    parser.add_argument("--seed", type=int, default=17)
    parser.add_argument("--holdout-fraction", type=float, default=0.2)
    parser.add_argument("--data-kind", choices=("synthetic", "official"), required=True)
    parser.add_argument("--other-unknown-mode-codes", nargs="*", required=True,
                        help="Explicit codes; an empty list disables this exclusion for synthetic tests only")
    args = parser.parse_args(argv)
    output_dir = args.output_dir if args.output_dir is not None else default_output_dir(args.data_kind)
    try:
        metrics = train_models(
            args.input, output_dir, seed=args.seed, holdout_fraction=args.holdout_fraction,
            other_unknown_mode_codes=args.other_unknown_mode_codes, data_kind=args.data_kind,
            models=args.models,
        )
    except (ValueError, OSError, ImportError) as exc:
        parser.error(str(exc))
    print(json.dumps(dict(data_kind=metrics["data_kind"], models=metrics["models"],
                          output_dir=str(output_dir))))


if __name__ == "__main__":
    main()
