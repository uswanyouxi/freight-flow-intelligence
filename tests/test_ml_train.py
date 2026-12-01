"""Synthetic baseline tests; Parquet integration requires existing PyArrow."""

from collections import Counter
import csv
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from freight.ml.labels import GroupKey, ModeLabel, build_mode_labels
from freight.ml.splitting import split_labels
from freight.ml.train import majority_mode, read_faf_parquet, train_baseline
from make_synthetic_faf_parquet import synthetic_rows, write_synthetic_parquet

ROOT = Path(__file__).resolve().parents[1]


class MajorityTests(unittest.TestCase):
    def test_training_counts_choose_winner(self):
        labels = [ModeLabel(GroupKey(2022, "01", "06", "02"), mode, 0.75)
                  for mode in ("02", "01", "02")]
        self.assertEqual(majority_mode(labels), "02")

    def test_count_tie_is_lexicographic(self):
        labels = [ModeLabel(GroupKey(2022, "01", "06", "02"), mode, 0.75)
                  for mode in ("02", "01")]
        self.assertEqual(majority_mode(labels), "01")
        self.assertEqual(majority_mode(reversed(labels)), "01")

    def test_empty_training_set_rejected(self):
        with self.assertRaisesRegex(ValueError, "empty training"):
            majority_mode([])


@unittest.skipUnless(importlib.util.find_spec("pyarrow"), "PyArrow is not installed in this interpreter")
class ParquetTrainingTests(unittest.TestCase):
    def setUp(self):
        import pyarrow as pa
        import pyarrow.parquet as pq

        self.pa, self.pq = pa, pq
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.input = Path(self.temp.name) / "synthetic.parquet"
        self.output = Path(self.temp.name) / "results"
        write_synthetic_parquet(self.input)

    def run_baseline(self, **kwargs):
        options = dict(seed=17, holdout_fraction=0.2,
                       other_unknown_mode_codes=("TEST_UNKNOWN",), data_kind="synthetic")
        options.update(kwargs)
        return train_baseline(self.input, self.output, **options)

    def read_csv(self, name):
        with (self.output / name).open(encoding="utf-8", newline="") as source:
            return list(csv.DictReader(source))

    def test_all_artifacts_and_scores_match_synthetic_holdout(self):
        metrics = self.run_baseline()
        with (self.output / "metrics.json").open(encoding="utf-8") as source:
            self.assertEqual(json.load(source), json.loads(json.dumps(metrics)))
        predictions = self.read_csv("holdout_predictions.csv")
        confusion = self.read_csv("confusion_matrix.csv")
        self.assertEqual(len(predictions), 6)
        self.assertEqual(len(confusion), 4)
        self.assertEqual(sum(int(row["count"]) for row in confusion), 6)
        self.assertEqual(metrics["counts"]["train_pairs"], 4)
        self.assertEqual(metrics["counts"]["holdout_pairs"], 1)
        self.assertEqual(metrics["counts"]["valid_labels"], 30)
        self.assertEqual(metrics["counts"]["exclusions_by_reason"], {
            "zero_total_tonnage": 1, "top_tonnage_tie": 1, "other_and_unknown_dominant": 1,
        })
        self.assertEqual(len(metrics["exclusions"]), 3)
        self.assertEqual(metrics["models"]["majority_class"]["predicted_mode_code"], "01")
        self.assertAlmostEqual(metrics["models"]["majority_class"]["accuracy"], 2 / 3)
        self.assertAlmostEqual(metrics["models"]["majority_class"]["macro_f1"], 0.4)
        self.assertEqual(metrics["data_kind"], "synthetic")
        for row in predictions + confusion:
            self.assertEqual(row["data_kind"], "synthetic")
            self.assertEqual(row["schema_status"], "pending_b_c_confirmation")
            self.assertEqual(row["run_id"], metrics["run_id"])
        self.assertEqual({row["sctg2"] for row in predictions}, {"02", "03", "04"})
        self.assertEqual({row["predicted_mode_code"] for row in predictions}, {"01"})
        self.assertTrue(all(float(row["dominant_mode_share"]) == 0.75 for row in predictions))
        actual = Counter((row["true_mode_code"], row["predicted_mode_code"]) for row in predictions)
        for row in confusion:
            self.assertEqual(int(row["count"]), actual[row["true_mode_code"], row["predicted_mode_code"]])
        train_pairs = {tuple(pair) for pair in metrics["state_pairs"]["train"]}
        holdout_pairs = {tuple(pair) for pair in metrics["state_pairs"]["holdout"]}
        self.assertFalse(train_pairs & holdout_pairs)

    def test_holdout_and_global_majority_cannot_change_training_prediction(self):
        rows = synthetic_rows()
        labels = build_mode_labels(rows, other_unknown_mode_codes=("TEST_UNKNOWN",)).labels
        split = split_labels(labels, seed=17, holdout_fraction=0.8)
        holdout_pairs = {label.state_pair for label in split.holdout}
        for row in rows:
            pair = tuple(sorted((row["origin_fips"], row["destination_fips"])))
            if pair in holdout_pairs:
                row["tonnage_thousand_tons"] = 12.0 if row["mode_code"] == "02" else 4.0
        all_labels = build_mode_labels(rows, other_unknown_mode_codes=("TEST_UNKNOWN",)).labels
        self.assertEqual(majority_mode(all_labels), "02")
        self.pq.write_table(self.pa.Table.from_pylist(rows), self.input)
        metrics = self.run_baseline(holdout_fraction=0.8)
        self.assertEqual(metrics["models"]["majority_class"]["predicted_mode_code"], "01")
        self.assertEqual(metrics["models"]["majority_class"]["accuracy"], 0)
        self.assertEqual({row["true_mode_code"] for row in self.read_csv("holdout_predictions.csv")}, {"02"})

    def test_cli_executes_real_module(self):
        process = subprocess.run([
            sys.executable, "-m", "freight.ml.train", "--input", str(self.input),
            "--output-dir", str(self.output), "--seed", "17", "--data-kind", "synthetic",
            "--other-unknown-mode-codes", "TEST_UNKNOWN",
        ], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertEqual(json.loads(process.stdout)["data_kind"], "synthetic")
        self.assertEqual({path.name for path in self.output.iterdir()}, {
            "metrics.json", "confusion_matrix.csv", "holdout_predictions.csv",
        })

    def test_missing_extra_or_duplicate_columns_rejected(self):
        table = self.pq.read_table(self.input)
        for invalid in (table.drop(["sctg2"]),
                        table.append_column("unexpected", self.pa.array([1] * table.num_rows)),
                        table.rename_columns(["year", "origin_fips", "destination_fips", "sctg2", "mode_code", "mode_code"])):
            with self.subTest(columns=invalid.column_names):
                self.pq.write_table(invalid, self.input)
                with self.assertRaises((ValueError, self.pa.ArrowInvalid)):
                    read_faf_parquet(self.input)

    def test_wrong_arrow_types_rejected_with_column_name(self):
        table = self.pq.read_table(self.input)
        for name, value in (("year", "2022"), ("origin_fips", 1),
                            ("destination_fips", 6), ("sctg2", 2), ("mode_code", 1),
                            ("tonnage_thousand_tons", "12"), ("tonnage_thousand_tons", True)):
            with self.subTest(name=name, value=value):
                invalid = table.set_column(table.column_names.index(name), name,
                                           self.pa.array([value] * table.num_rows))
                self.pq.write_table(invalid, self.input)
                with self.assertRaisesRegex(ValueError, name):
                    read_faf_parquet(self.input)

    def test_null_values_rejected_with_column_name(self):
        table = self.pq.read_table(self.input)
        for name in table.column_names:
            with self.subTest(name=name):
                values = table[name].to_pylist()
                values[0] = None
                invalid = table.set_column(table.column_names.index(name), name,
                                           self.pa.array(values, type=table[name].type))
                self.pq.write_table(invalid, self.input)
                with self.assertRaisesRegex(ValueError, name):
                    read_faf_parquet(self.input)

    def test_out_of_scope_rows_rejected(self):
        for changes, error in (({"year": 2023}, "2022"),
                               ({"destination_fips": "01"}, "interstate")):
            rows = synthetic_rows()
            rows[0].update(changes)
            self.pq.write_table(self.pa.Table.from_pylist(rows), self.input)
            with self.subTest(changes=changes), self.assertRaisesRegex(ValueError, error):
                self.run_baseline()

    def test_bad_tonnage_fails_without_writing_results(self):
        for tons in (-1.0, float("nan"), float("inf")):
            rows = synthetic_rows()
            rows[0]["tonnage_thousand_tons"] = tons
            self.pq.write_table(self.pa.Table.from_pylist(rows), self.input)
            with self.subTest(tons=tons), self.assertRaisesRegex(ValueError, "tonnage"):
                self.run_baseline()
        self.assertFalse(self.output.exists())

    def test_official_rejects_explicit_synthetic_metadata(self):
        with self.assertRaisesRegex(ValueError, "marked synthetic"):
            self.run_baseline(data_kind="official", other_unknown_mode_codes=("7",))

    def test_cli_invalid_schema_has_clear_failure(self):
        self.pq.write_table(self.pq.read_table(self.input).drop(["sctg2"]), self.input)
        process = subprocess.run([
            sys.executable, "-m", "freight.ml.train", "--input", str(self.input),
            "--output-dir", str(self.output), "--data-kind", "synthetic",
            "--other-unknown-mode-codes", "TEST_UNKNOWN",
        ], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(process.returncode, 2)
        self.assertIn("sctg2", process.stderr)
        self.assertIn("missing", process.stderr)
        self.assertFalse(self.output.exists())


if __name__ == "__main__":
    unittest.main()
