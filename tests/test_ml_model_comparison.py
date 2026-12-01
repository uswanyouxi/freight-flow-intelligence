"""Synthetic four-model regressions; all outputs stay in temporary directories."""

from collections import Counter
import csv
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from freight.ml import train
from freight.ml.labels import build_mode_labels
from freight.ml.splitting import split_labels
from make_synthetic_faf_parquet import synthetic_rows, write_synthetic_parquet

ROOT = Path(__file__).resolve().parents[1]
MODELS = ("majority_class", "logistic_regression", "decision_tree", "random_forest")
FEATURES = ("origin_fips", "destination_fips", "sctg2")
AVAILABLE = all(importlib.util.find_spec(name) is not None for name in ("pyarrow", "sklearn"))


@unittest.skipUnless(AVAILABLE, "Four-model tests require PyArrow and scikit-learn")
class ModelComparisonTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.workdir = Path(self.temp.name)
        self.input = self.workdir / "synthetic.parquet"
        self.output = self.workdir / "results"
        write_synthetic_parquet(self.input)
        self.options = dict(seed=17, holdout_fraction=0.2,
                            other_unknown_mode_codes=("TEST_UNKNOWN",), data_kind="synthetic")

    def run_cli(self, models=None):
        # A temporary cwd protects the repository's existing demonstration outputs.
        env = os.environ.copy()
        env["PYTHONPATH"] = os.pathsep.join(filter(None, (str(ROOT), env.get("PYTHONPATH"))))
        command = [sys.executable, "-m", "freight.ml.train", "--input", str(self.input),
                   "--seed", "17", "--holdout-fraction", "0.2", "--data-kind", "synthetic"]
        if models is not None:
            command.extend(("--models", models))
        command.extend(("--other-unknown-mode-codes", "TEST_UNKNOWN"))
        return subprocess.run(command, cwd=self.workdir, env=env, capture_output=True, text=True)

    def read_outputs(self, directory=None):
        directory = self.output if directory is None else directory
        metrics = json.loads((directory / "metrics.json").read_text(encoding="utf-8"))
        with (directory / "confusion_matrix.csv").open(encoding="utf-8", newline="") as source:
            confusion = list(csv.DictReader(source))
        with (directory / "holdout_predictions.csv").open(encoding="utf-8", newline="") as source:
            predictions = list(csv.DictReader(source))
        return metrics, confusion, predictions

    def test_all_cli_uses_default_synthetic_directory(self):
        process = self.run_cli("all")
        self.assertEqual(process.returncode, 0, process.stderr)
        summary = json.loads(process.stdout)
        self.assertEqual(set(summary["models"]), set(MODELS))
        self.assertEqual(Path(summary["output_dir"]), Path("artifacts/ml-synthetic"))
        directory = self.workdir / "artifacts" / "ml-synthetic"
        self.assertEqual({path.name for path in directory.iterdir()}, {
            "metrics.json", "confusion_matrix.csv", "holdout_predictions.csv",
        })
        self.assertFalse((self.workdir / "artifacts" / "ml").exists())
        metrics, _, predictions = self.read_outputs(directory)
        self.assertEqual(set(metrics["models"]), set(MODELS))
        self.assertEqual(Counter(row["model"] for row in predictions), dict.fromkeys(MODELS, 6))

    def test_legacy_cli_defaults_to_baseline_in_synthetic_directory(self):
        process = self.run_cli()
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertEqual(set(json.loads(process.stdout)["models"]), {"majority_class"})
        metrics, _, _ = self.read_outputs(self.workdir / "artifacts" / "ml-synthetic")
        self.assertEqual(set(metrics["models"]), {"majority_class"})

    def test_shared_holdout_run_id_synthetic_flags_and_metrics(self):
        from sklearn.metrics import accuracy_score, balanced_accuracy_score, f1_score

        train.train_models(self.input, self.output, models="all", **self.options)
        metrics, confusion, predictions = self.read_outputs()
        self.assertEqual(set(metrics["models"]), set(MODELS))
        self.assertEqual({row["model"] for row in confusion}, set(MODELS))
        self.assertEqual({row["model"] for row in predictions}, set(MODELS))
        self.assertTrue(metrics["run_id"])
        self.assertEqual({row["run_id"] for row in confusion + predictions}, {metrics["run_id"]})
        self.assertEqual(metrics["data_kind"], "synthetic")
        self.assertEqual({row["data_kind"] for row in confusion + predictions}, {"synthetic"})
        self.assertEqual({row["schema_status"] for row in confusion + predictions},
                         {"pending_b_c_confirmation"})
        train_pairs = {tuple(pair) for pair in metrics["state_pairs"]["train"]}
        holdout_pairs = {tuple(pair) for pair in metrics["state_pairs"]["holdout"]}
        self.assertEqual((len(train_pairs), len(holdout_pairs)), (4, 1))
        self.assertFalse(train_pairs & holdout_pairs)
        labels = build_mode_labels(train.read_faf_parquet(self.input),
                                   other_unknown_mode_codes=("TEST_UNKNOWN",)).labels
        self.assertEqual(train_pairs | holdout_pairs, {label.state_pair for label in labels})
        # Compute the actual held-out observations, including both directions and commodities.
        split = split_labels(labels, seed=17, holdout_fraction=0.2)
        expected_keys = [tuple(str(value) for value in label.group_key) for label in split.holdout]
        key_fields = ("year", "origin_fips", "destination_fips", "sctg2")
        reference_details = None
        for model in MODELS:
            with self.subTest(model=model):
                records = [row for row in predictions if row["model"] == model]
                self.assertEqual([tuple(row[key] for key in key_fields) for row in records], expected_keys)
                details = [(row["true_mode_code"], row["dominant_mode_share"]) for row in records]
                if reference_details is None:
                    reference_details = details
                self.assertEqual(details, reference_details)
                actual = [row["true_mode_code"] for row in records]
                predicted = [row["predicted_mode_code"] for row in records]
                score = metrics["models"][model]
                self.assertEqual(score["holdout_support"], {"01": 4, "02": 2})
                self.assertAlmostEqual(score["accuracy"], accuracy_score(actual, predicted))
                self.assertAlmostEqual(score["macro_f1"], f1_score(
                    actual, predicted, average="macro", labels=metrics["class_labels"], zero_division=0))
                self.assertAlmostEqual(score["balanced_accuracy"], balanced_accuracy_score(actual, predicted))
                self.assertEqual(score["features"], [] if model == "majority_class" else list(FEATURES))
                matrix = Counter(zip(actual, predicted))
                cells = [row for row in confusion if row["model"] == model]
                self.assertEqual(len(cells), len(metrics["class_labels"]) ** 2)
                self.assertEqual(sum(int(row["count"]) for row in cells), len(split.holdout))
                for row in cells:
                    self.assertEqual(int(row["count"]), matrix[row["true_mode_code"], row["predicted_mode_code"]])

    def test_encoders_fit_train_only_and_ignore_unseen_holdout_categories(self):
        labels = build_mode_labels(train.read_faf_parquet(self.input),
                                   other_unknown_mode_codes=("TEST_UNKNOWN",)).labels
        split = split_labels(labels, seed=17, holdout_fraction=0.2)
        expected_train = [[getattr(label.group_key, field) for field in FEATURES] for label in split.train]
        expected_holdout = [[getattr(label.group_key, field) for field in FEATURES] for label in split.holdout]
        self.assertEqual(train.feature_rows(split.train), expected_train)
        expected_categories = [set(values) for values in zip(*expected_train)]
        self.assertTrue(any(set(values) - categories
                            for values, categories in zip(zip(*expected_holdout), expected_categories)))
        pipelines = train.make_model_pipelines(17)
        with patch("freight.ml.train.make_model_pipelines", return_value=pipelines), \
                patch("freight.ml.train.split_labels", wraps=split_labels) as splitter:
            train.train_models(self.input, self.output, models="all", **self.options)
        splitter.assert_called_once()
        for name, pipeline in pipelines.items():
            with self.subTest(model=name):
                encoder = pipeline.steps[0][1]
                self.assertEqual(encoder.handle_unknown, "ignore")
                self.assertEqual([set(values) for values in encoder.categories_], expected_categories)
                self.assertEqual(len(pipeline.predict(expected_holdout)), len(split.holdout))

    def test_single_training_class_errors_but_baseline_still_runs(self):
        import pyarrow as pa
        import pyarrow.parquet as pq

        rows = synthetic_rows()[:60]
        labels = build_mode_labels(rows, other_unknown_mode_codes=()).labels
        held_pairs = {label.state_pair for label in split_labels(labels, seed=17).holdout}
        for row in rows:
            pair = tuple(sorted((row["origin_fips"], row["destination_fips"])))
            winner = "02" if pair in held_pairs else "01"
            row["tonnage_thousand_tons"] = 12.0 if row["mode_code"] == winner else 4.0
        labels = build_mode_labels(rows, other_unknown_mode_codes=()).labels
        self.assertEqual({label.mode_code for label in labels}, {"01", "02"})
        self.assertEqual({label.mode_code for label in split_labels(labels, seed=17).train}, {"01"})
        pq.write_table(pa.Table.from_pylist(rows), self.input)
        process = self.run_cli("all")
        self.assertEqual(process.returncode, 2)
        self.assertIn("at least 2 training classes", process.stderr)
        self.assertFalse((self.workdir / "artifacts" / "ml-synthetic").exists())
        baseline = self.run_cli()
        self.assertEqual(baseline.returncode, 0, baseline.stderr)
        metrics, _, _ = self.read_outputs(self.workdir / "artifacts" / "ml-synthetic")
        self.assertEqual(metrics["models"]["majority_class"]["predicted_mode_code"], "01")

    def test_fixed_seed_reproduces_predictions(self):
        train.train_models(self.input, self.output, models="all", **self.options)
        first, _, first_predictions = self.read_outputs()
        train.train_models(self.input, self.output, models="all", **self.options)
        second, _, second_predictions = self.read_outputs()
        self.assertEqual(first["state_pairs"], second["state_pairs"])
        self.assertEqual(first["models"], second["models"])
        self.assertEqual([{key: value for key, value in row.items() if key != "run_id"}
                          for row in first_predictions],
                         [{key: value for key, value in row.items() if key != "run_id"}
                          for row in second_predictions])


if __name__ == "__main__":
    unittest.main()
