"""Synthetic-only tests; no official mode dictionary or training split implied."""

import csv
from pathlib import Path
import unittest

from freight.ml.grouping import assert_no_state_pair_overlap, state_pair_key
from freight.ml.labels import GroupKey, build_mode_labels


def synthetic_row(origin="01", destination="06", commodity="02", mode="01", tons="3", year=2022):
    return dict(
        year=year,
        origin_fips=origin,
        destination_fips=destination,
        sctg2=commodity,
        mode_code=mode,
        tonnage_thousand_tons=tons,
    )


class FixtureLabelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = Path(__file__).parent / "fixtures" / "faf_mode_flows_sample.csv"
        with path.open(encoding="utf-8", newline="") as source:
            cls.rows = list(csv.DictReader(source))
        # Explicit fixture-only setting; official unknown codes await A's inspection.
        cls.result = build_mode_labels(cls.rows, other_unknown_mode_codes=())

    def test_nc_to_va_label_and_share(self):
        labels = {label.group_key: label for label in self.result.labels}
        label = labels[GroupKey(2022, "37", "51", "02")]
        self.assertEqual(label.mode_code, "1")
        self.assertAlmostEqual(label.share, 0.75)

    def test_va_to_nc_label_and_share(self):
        labels = {label.group_key: label for label in self.result.labels}
        label = labels[GroupKey(2022, "51", "37", "02")]
        self.assertEqual(label.mode_code, "2")
        self.assertAlmostEqual(label.share, 0.75)

    def test_reverse_pairs_have_same_group_key(self):
        self.assertEqual(state_pair_key("37", "51"), state_pair_key("51", "37"))

    def test_tied_pair_is_recorded_and_excluded(self):
        self.assertEqual(len(self.result.exclusions), 1)
        excluded = self.result.exclusions[0]
        self.assertEqual(excluded.group_key, GroupKey(2022, "36", "34", "02"))
        self.assertEqual(excluded.reason, "top_tonnage_tie")
        self.assertNotIn(excluded.group_key, {label.group_key for label in self.result.labels})

    def test_fixture_has_only_one_valid_undirected_pair(self):
        self.assertEqual(len(self.result.labels), 2)
        self.assertEqual({label.state_pair for label in self.result.labels}, {("37", "51")})
        # One valid pair cannot support a meaningful multi-partition training split.


class SyntheticLabelTests(unittest.TestCase):
    def build(self, rows, unknown=()):
        return build_mode_labels(rows, other_unknown_mode_codes=unknown)

    def test_rows_aggregate_by_mode_and_preserve_leading_zeros(self):
        result = self.build([
            synthetic_row(tons="0.1"), synthetic_row(tons="0.2"),
            synthetic_row(mode="02", tons="0.1"),
        ])
        self.assertEqual(len(result.labels), 1)
        label = result.labels[0]
        self.assertEqual(label.group_key, GroupKey(2022, "01", "06", "02"))
        self.assertEqual(label.mode_code, "01")
        self.assertAlmostEqual(label.share, 0.75)
        self.assertEqual(label.state_pair, ("01", "06"))

    def test_zero_total_is_recorded_before_tie(self):
        result = self.build([synthetic_row(tons="0"), synthetic_row(mode="02", tons="0")])
        self.assertEqual(result.labels, ())
        self.assertEqual(result.exclusions[0].group_key, GroupKey(2022, "01", "06", "02"))
        self.assertEqual(result.exclusions[0].reason, "zero_total_tonnage")

    def test_explicit_synthetic_unknown_code_dominates(self):
        rows = [synthetic_row(mode="TEST_UNKNOWN", tons="8"), synthetic_row(tons="2")]
        result = self.build(rows, unknown={"TEST_UNKNOWN"})
        self.assertEqual(result.labels, ())
        self.assertEqual(result.exclusions[0].group_key, GroupKey(2022, "01", "06", "02"))
        self.assertEqual(result.exclusions[0].reason, "other_and_unknown_dominant")
        self.assertEqual(self.build(rows).labels[0].mode_code, "TEST_UNKNOWN")

    def test_unknown_nondominant_keeps_label_and_full_denominator(self):
        result = self.build([
            synthetic_row(tons="3"), synthetic_row(mode="TEST_UNKNOWN", tons="1"),
        ], unknown={"TEST_UNKNOWN"})
        self.assertEqual(result.exclusions, ())
        self.assertAlmostEqual(result.labels[0].share, 0.75)

    def test_aggregate_tie_is_excluded_even_with_unknown(self):
        result = self.build([
            synthetic_row(tons="0.1"), synthetic_row(tons="0.2"),
            synthetic_row(mode="TEST_UNKNOWN", tons="0.3"),
        ], unknown={"TEST_UNKNOWN"})
        self.assertEqual(result.labels, ())
        self.assertEqual(result.exclusions[0].reason, "top_tonnage_tie")

    def test_commodities_and_years_keep_labels_but_share_pair(self):
        rows = [synthetic_row(), synthetic_row(commodity="03", mode="02"),
                synthetic_row(year=2023)]
        result = self.build(rows)
        self.assertEqual(len(result.labels), 3)
        self.assertEqual({label.state_pair for label in result.labels}, {("01", "06")})
        self.assertEqual(len({label.group_key for label in result.labels}), 3)

    def test_empty_input(self):
        result = self.build([])
        self.assertEqual(result.labels, ())
        self.assertEqual(result.exclusions, ())

    def test_invalid_tonnage_rejected(self):
        for value in ("-1", "NaN", "Infinity", "bad", None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.build([synthetic_row(tons=value)])

    def test_numeric_codes_rejected_instead_of_losing_zeros(self):
        for column in ("origin_fips", "destination_fips", "sctg2", "mode_code"):
            row = synthetic_row()
            row[column] = 1
            with self.subTest(column=column), self.assertRaises(ValueError):
                self.build([row])

    def test_unknown_configuration_must_be_explicit_collection(self):
        with self.assertRaises(TypeError):
            build_mode_labels([])
        with self.assertRaises(ValueError):
            self.build([], unknown="TEST_UNKNOWN")

    def test_input_order_does_not_change_results(self):
        rows = [synthetic_row(), synthetic_row(mode="02", tons="1"),
                synthetic_row(origin="37", destination="51")]
        self.assertEqual(self.build(rows), self.build(reversed(rows)))


class PartitionOverlapTests(unittest.TestCase):
    def test_extra_synthetic_pairs_are_disjoint(self):
        assert_no_state_pair_overlap({
            "train": [("01", "06"), ("06", "01")],
            "validation": [("37", "51")],
            "holdout": [("36", "34")],
        })

    def test_reverse_pair_leakage_rejected_for_each_partition_combination(self):
        for left, right in (("train", "validation"), ("train", "holdout"),
                            ("validation", "holdout")):
            with self.subTest(left=left, right=right), self.assertRaisesRegex(ValueError, "overlap"):
                assert_no_state_pair_overlap({left: [("01", "06")], right: [("06", "01")]})

    def test_different_commodities_cannot_cross_partitions(self):
        labels = build_mode_labels([
            synthetic_row(commodity="02"), synthetic_row(commodity="03"),
        ], other_unknown_mode_codes=()).labels
        with self.assertRaisesRegex(ValueError, "overlap"):
            assert_no_state_pair_overlap({
                "train": [labels[0].state_pair], "holdout": [labels[1].state_pair],
            })

    def test_invalid_fips_cannot_be_normalized_silently(self):
        for origin in (1, "1", " 01", "AA"):
            with self.subTest(origin=origin), self.assertRaises(ValueError):
                state_pair_key(origin, "06")


if __name__ == "__main__":
    unittest.main()
