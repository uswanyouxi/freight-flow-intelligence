"""Official-format behavior using fabricated fixtures, never the real dataset."""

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
from make_synthetic_faf_parquet import synthetic_rows

ROOT = Path(__file__).resolve().parents[1]


class OutputRoutingTests(unittest.TestCase):
    def test_defaults_are_distinct_and_unknown_kinds_fail(self):
        self.assertEqual(train.default_output_dir("official"), Path("artifacts/ml"))
        self.assertEqual(train.default_output_dir("synthetic"), Path("artifacts/ml-synthetic"))
        with self.assertRaisesRegex(ValueError, "data_kind"):
            train.default_output_dir("unverified")


class OfficialCodeValidationTests(unittest.TestCase):
    def test_invalid_official_codes_fail_before_reading_or_labeling(self):
        invalid = ((), [], None, ("TEST_UNKNOWN",), ("7", "TEST_UNKNOWN"),
                   ("7", "1"), ("07",), (" 7",), (7,), ([],), "7")
        for codes in invalid:
            for entrypoint in (train.train_models, train.train_baseline):
                with self.subTest(codes=codes, entrypoint=entrypoint.__name__), \
                        patch("freight.ml.train.read_faf_parquet") as reader, \
                        patch("freight.ml.train.build_mode_labels") as labeler:
                    with self.assertRaisesRegex(ValueError, "exactly.*7"):
                        entrypoint(Path("not_read.parquet"), seed=17, holdout_fraction=0.2,
                                   data_kind="official", other_unknown_mode_codes=codes)
                    reader.assert_not_called()
                    labeler.assert_not_called()

    def test_exact_official_set_reaches_reader(self):
        for codes in (("7",), {"7"}, ("7", "7")):
            with self.subTest(codes=codes), \
                    patch("freight.ml.train.read_faf_parquet", side_effect=RuntimeError("reader reached")) as reader:
                with self.assertRaisesRegex(RuntimeError, "reader reached"):
                    train.train_models(Path("not_read.parquet"), seed=17, holdout_fraction=0.2,
                                       data_kind="official", other_unknown_mode_codes=codes)
                reader.assert_called_once()


@unittest.skipUnless(importlib.util.find_spec("pyarrow"), "PyArrow is required")
class OfficialModeTests(unittest.TestCase):
    def setUp(self):
        import pyarrow as pa
        import pyarrow.parquet as pq

        self.pa, self.pq = pa, pq
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.workdir = Path(self.temp.name)
        self.input = self.workdir / "fabricated_official_format.parquet"
        # Artificial values exercise routing and official code configuration only.
        rows = synthetic_rows()
        for row in rows:
            row["mode_code"] = {"01": "1", "02": "2", "TEST_UNKNOWN": "7"}[row["mode_code"]]
        self.table = pa.Table.from_pylist(rows).replace_schema_metadata(None)
        self.pq.write_table(self.table, self.input)
        self.options = dict(seed=17, holdout_fraction=0.2,
                            other_unknown_mode_codes=("7",), data_kind="official")

    def cli(self, *extra, kind="official", models="baseline", codes=("7",)):
        env = os.environ.copy()
        env["PYTHONPATH"] = os.pathsep.join(filter(None, (str(ROOT), env.get("PYTHONPATH"))))
        return subprocess.run([
            sys.executable, "-m", "freight.ml.train", "--input", str(self.input),
            "--data-kind", kind, "--models", models, *extra,
            "--other-unknown-mode-codes", *codes,
        ], cwd=self.workdir, env=env, capture_output=True, text=True)

    def test_official_cli_rejects_empty_wrong_and_extra_codes(self):
        for codes in ((), ("TEST_UNKNOWN",), ("7", "TEST_UNKNOWN")):
            with self.subTest(codes=codes):
                process = self.cli(codes=codes)
                self.assertEqual(process.returncode, 2)
                self.assertIn("exactly {'7'}", process.stderr)
                self.assertIn("--other-unknown-mode-codes 7", process.stderr)
                self.assertFalse((self.workdir / "artifacts").exists())

    def test_synthetic_cli_keeps_test_codes_and_empty_configuration(self):
        self.pq.write_table(self.pa.Table.from_pylist(synthetic_rows()).replace_schema_metadata(
            {b"data_kind": b"synthetic"}), self.input)
        for codes, expected_labels in ((("TEST_UNKNOWN",), 30), ((), 31)):
            with self.subTest(codes=codes):
                process = self.cli(kind="synthetic", codes=codes)
                self.assertEqual(process.returncode, 0, process.stderr)
                metrics = json.loads((self.workdir / "artifacts" / "ml-synthetic" / "metrics.json").read_text(encoding="utf-8"))
                self.assertEqual(metrics["other_unknown_mode_codes"], list(codes))
                self.assertEqual(metrics["counts"]["valid_labels"], expected_labels)

    def test_official_cli_without_metadata_uses_default_ml_directory(self):
        process = self.cli()
        self.assertEqual(process.returncode, 0, process.stderr)
        summary = json.loads(process.stdout)
        self.assertEqual(Path(summary["output_dir"]), Path("artifacts/ml"))
        directory = self.workdir / "artifacts" / "ml"
        self.assertFalse((self.workdir / "artifacts" / "ml-synthetic").exists())
        metrics = json.loads((directory / "metrics.json").read_text(encoding="utf-8"))
        self.assertEqual(metrics["data_kind"], "official")
        self.assertEqual(metrics["other_unknown_mode_codes"], ["7"])
        self.assertEqual(metrics["counts"]["valid_labels"], 30)
        self.assertEqual(metrics["counts"]["exclusions_by_reason"]["other_and_unknown_dominant"], 1)
        for filename in ("confusion_matrix.csv", "holdout_predictions.csv"):
            with (directory / filename).open(encoding="utf-8", newline="") as source:
                rows = list(csv.DictReader(source))
            self.assertTrue(rows)
            self.assertEqual({row["run_id"] for row in rows}, {metrics["run_id"]})
            self.assertEqual({row["data_kind"] for row in rows}, {"official"})

    def test_synthetic_default_remains_separate(self):
        process = self.cli(kind="synthetic")
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertEqual(Path(json.loads(process.stdout)["output_dir"]), Path("artifacts/ml-synthetic"))
        self.assertFalse((self.workdir / "artifacts" / "ml").exists())

    def test_explicit_output_directory_overrides_both_defaults(self):
        output = self.workdir / "chosen"
        process = self.cli("--output-dir", str(output))
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertTrue((output / "metrics.json").is_file())
        self.assertFalse((self.workdir / "artifacts").exists())

    def test_official_api_uses_data_kind_default_without_changing_cwd(self):
        # Resolve relative output under a temporary root without mutating process cwd.
        output = self.workdir / "artifacts" / "ml"
        with patch("freight.ml.train.default_output_dir", return_value=output):
            metrics = train.train_baseline(self.input, **self.options)
        self.assertEqual(metrics["data_kind"], "official")
        self.assertTrue((output / "metrics.json").is_file())

    def test_explicit_synthetic_metadata_rejected_before_any_output(self):
        for marker in (b"synthetic", b" Synthetic "):
            with self.subTest(marker=marker):
                self.pq.write_table(self.table.replace_schema_metadata({b"data_kind": marker}), self.input)
                output = self.workdir / "rejected"
                with self.assertRaisesRegex(ValueError, "marked synthetic"):
                    train.train_baseline(self.input, output, **self.options)
                process = self.cli()
                self.assertEqual(process.returncode, 2)
                self.assertIn("marked synthetic", process.stderr)
                self.assertFalse(output.exists())
                self.assertFalse((self.workdir / "artifacts").exists())

    def test_explicit_synthetic_metadata_remains_usable_in_synthetic_mode(self):
        self.pq.write_table(self.table.replace_schema_metadata({b"data_kind": b"synthetic"}), self.input)
        process = self.cli(kind="synthetic")
        self.assertEqual(process.returncode, 0, process.stderr)

    @unittest.skipUnless(importlib.util.find_spec("sklearn"), "scikit-learn is required")
    def test_official_four_model_cli_shares_holdout_and_run_id(self):
        self.pq.write_table(self.table.replace_schema_metadata({b"data_kind": b"official"}), self.input)
        process = self.cli(models="all")
        self.assertEqual(process.returncode, 0, process.stderr)
        directory = self.workdir / "artifacts" / "ml"
        metrics = json.loads((directory / "metrics.json").read_text(encoding="utf-8"))
        self.assertEqual(set(metrics["models"]), set(train.ALL_MODELS))
        with (directory / "holdout_predictions.csv").open(encoding="utf-8", newline="") as source:
            predictions = list(csv.DictReader(source))
        with (directory / "confusion_matrix.csv").open(encoding="utf-8", newline="") as source:
            confusion = list(csv.DictReader(source))
        self.assertEqual({row["run_id"] for row in predictions + confusion}, {metrics["run_id"]})
        self.assertEqual({row["data_kind"] for row in predictions + confusion}, {"official"})
        keys = ("year", "origin_fips", "destination_fips", "sctg2", "true_mode_code")
        reference = None
        for model in train.ALL_MODELS:
            records = [row for row in predictions if row["model"] == model]
            self.assertEqual(len(records), 6)
            current = Counter(tuple(row[key] for key in keys) for row in records)
            if reference is None:
                reference = current
            self.assertEqual(current, reference)


if __name__ == "__main__":
    unittest.main()
