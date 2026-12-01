"""Synthetic-only majority baseline CLI; output schemas await B/C confirmation."""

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
SCHEMA_VERSION = "0.1-draft"
SCHEMA_STATUS = "pending_b_c_confirmation"
COLUMNS = (
    "year", "origin_fips", "destination_fips", "sctg2", "mode_code",
    "tonnage_thousand_tons",
)


def read_faf_parquet(path: Path) -> list[dict]:
    """Validate Arrow types and values without coercing codes or suppressed data."""
    import pyarrow as pa
    import pyarrow.parquet as pq

    table = pq.read_table(path)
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


def _write_csv(path, rows, fields):
    with path.open("w", encoding="utf-8", newline="") as destination:
        writer = csv.DictWriter(destination, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def train_baseline(
    input_path: Path, output_dir: Path, *, seed: int, holdout_fraction: float,
    other_unknown_mode_codes, data_kind: str,
) -> dict:
    """Run the label/split/baseline path; official-data runs are not enabled yet."""
    if data_kind != "synthetic":
        raise ValueError("This round supports data_kind=synthetic only; official codes await A")
    input_path, output_dir = Path(input_path), Path(output_dir)
    if isinstance(other_unknown_mode_codes, str):
        raise ValueError("Pass a collection of Other and Unknown codes, not a string")
    unknown_codes = tuple(other_unknown_mode_codes)
    rows = read_faf_parquet(input_path)
    result = build_mode_labels(rows, other_unknown_mode_codes=unknown_codes)
    split = split_labels(result.labels, seed=seed, holdout_fraction=holdout_fraction)
    prediction = majority_mode(split.train)
    classes = sorted({label.mode_code for label in result.labels})
    matrix = Counter((label.mode_code, prediction) for label in split.holdout)
    correct = sum(label.mode_code == prediction for label in split.holdout)
    f1s = []
    for mode in classes:
        tp = matrix[mode, mode]
        actual = sum(matrix[mode, other] for other in classes)
        predicted = sum(matrix[other, mode] for other in classes)
        f1s.append(2 * tp / (actual + predicted) if actual + predicted else 0.0)
    common = dict(schema_version=SCHEMA_VERSION, schema_status=SCHEMA_STATUS,
                  run_id=uuid4().hex, data_kind=data_kind)
    import pyarrow as pa

    metrics = dict(
        **common,
        input_path=str(input_path), input_sha256=hashlib.sha256(input_path.read_bytes()).hexdigest(),
        seed=seed, holdout_fraction=holdout_fraction, split_method="undirected_state_pair",
        other_unknown_mode_codes=sorted(set(unknown_codes)), features=[], class_labels=classes,
        counts=dict(input_rows=len(rows), valid_labels=len(result.labels),
                    exclusions_by_reason=dict(Counter(item.reason for item in result.exclusions)),
                    train_rows=len(split.train), holdout_rows=len(split.holdout),
                    train_pairs=len({item.state_pair for item in split.train}),
                    holdout_pairs=len({item.state_pair for item in split.holdout})),
        state_pairs=dict(train=sorted({item.state_pair for item in split.train}),
                         holdout=sorted({item.state_pair for item in split.holdout})),
        exclusions=[dict(**item.group_key._asdict(), reason=item.reason) for item in result.exclusions],
        models={MODEL: dict(predicted_mode_code=prediction, accuracy=correct / len(split.holdout),
                            macro_f1=sum(f1s) / len(f1s))},
        metric_policy=dict(class_labels="union_of_train_and_holdout_labels", zero_division=0),
        majority_tie_break="lexicographic_mode_code", package_versions=dict(python=platform.python_version(),
                                                                          pyarrow=pa.__version__),
    )
    confusion = [dict(**common, model=MODEL, true_mode_code=true,
                      predicted_mode_code=predicted, count=matrix[true, predicted])
                 for true in classes for predicted in classes]
    predictions = [dict(
        **common, model=MODEL, **label.group_key._asdict(),
        pair_fips_low=label.state_pair[0], pair_fips_high=label.state_pair[1],
        true_mode_code=label.mode_code, predicted_mode_code=prediction,
        dominant_mode_share=label.share,
    ) for label in split.holdout]
    output_dir.mkdir(parents=True, exist_ok=True)
    with (output_dir / "metrics.json").open("w", encoding="utf-8") as destination:
        json.dump(metrics, destination, indent=2, allow_nan=False)
        destination.write("\n")
    _write_csv(output_dir / "confusion_matrix.csv", confusion, list(confusion[0]))
    _write_csv(output_dir / "holdout_predictions.csv", predictions, list(predictions[0]))
    return metrics


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, default=Path("artifacts/ml"))
    parser.add_argument("--seed", type=int, default=17)
    parser.add_argument("--holdout-fraction", type=float, default=0.2)
    parser.add_argument("--data-kind", choices=("synthetic",), required=True)
    parser.add_argument("--other-unknown-mode-codes", nargs="*", required=True,
                        help="Explicit codes; an empty list disables this exclusion for synthetic tests only")
    args = parser.parse_args(argv)
    try:
        metrics = train_baseline(
            args.input, args.output_dir, seed=args.seed, holdout_fraction=args.holdout_fraction,
            other_unknown_mode_codes=args.other_unknown_mode_codes, data_kind=args.data_kind,
        )
    except (ValueError, OSError, ImportError) as exc:
        parser.error(str(exc))
    print(json.dumps(dict(data_kind=metrics["data_kind"], models=metrics["models"],
                          output_dir=str(args.output_dir))))


if __name__ == "__main__":
    main()
