"""Multiple synthetic pairs, without pretending the shared CSV is a training set."""

import csv
from pathlib import Path
from random import getstate
import unittest
from unittest.mock import patch

from freight.ml.grouping import assert_no_state_pair_overlap
from freight.ml.labels import GroupKey, ModeLabel, build_mode_labels
from freight.ml.splitting import split_labels


def synthetic_labels():
    return tuple(
        ModeLabel(GroupKey(2022, origin, destination, commodity), "1", 0.75)
        for left, right in (("01", "06"), ("37", "51"), ("36", "34"), ("12", "13"), ("04", "08"))
        for origin, destination in ((left, right), (right, left))
        for commodity in ("02", "03")
    )


class SplitTests(unittest.TestCase):
    def test_decimal_boundary_keeps_seven_of_fifty_pairs(self):
        labels = tuple(
            ModeLabel(GroupKey(2022, "01", f"{code:02d}", "02"), "1", 0.75)
            for code in range(2, 52)
        )
        split = split_labels(labels, seed=17, holdout_fraction=0.14)
        self.assertEqual((len(split.train), len(split.holdout)), (43, 7))
        # A fraction genuinely above the boundary must still round upward.
        self.assertEqual(len(split_labels(labels, seed=17, holdout_fraction=0.14001).holdout), 8)

    def test_reproducible_even_when_input_reordered(self):
        labels = synthetic_labels()
        expected = split_labels(labels, seed=17, holdout_fraction=0.4)
        self.assertEqual(expected, split_labels(labels, seed=17, holdout_fraction=0.4))
        self.assertEqual(expected, split_labels(reversed(labels), seed=17, holdout_fraction=0.4))

    def test_groups_stay_whole_and_every_label_assigned_once(self):
        labels = synthetic_labels()
        split = split_labels(labels, seed=17, holdout_fraction=0.4)
        train_pairs = {label.state_pair for label in split.train}
        holdout_pairs = {label.state_pair for label in split.holdout}
        self.assertEqual((len(train_pairs), len(holdout_pairs)), (3, 2))
        self.assertFalse(train_pairs & holdout_pairs)
        self.assertCountEqual(split.train + split.holdout, labels)
        for partition in (split.train, split.holdout):
            for pair in {label.state_pair for label in partition}:
                members = [label for label in partition if label.state_pair == pair]
                self.assertEqual(len(members), 4)  # Both directions and both commodities.

    def test_calls_existing_overlap_check(self):
        with patch("freight.ml.splitting.assert_no_state_pair_overlap",
                   wraps=assert_no_state_pair_overlap) as check:
            split_labels(synthetic_labels(), seed=17)
        check.assert_called_once()

    def test_does_not_modify_global_random_state(self):
        before = getstate()
        split_labels(synthetic_labels(), seed=17)
        self.assertEqual(getstate(), before)

    def test_seed_can_change_assignment(self):
        assignments = {
            frozenset(label.state_pair for label in split_labels(synthetic_labels(), seed=seed).holdout)
            for seed in range(10)
        }
        self.assertGreater(len(assignments), 1)

    def test_empty_or_single_pair_has_clear_error(self):
        for labels in ((), synthetic_labels()[:4]):
            with self.subTest(labels=labels), self.assertRaisesRegex(ValueError, "at least 2 undirected"):
                split_labels(labels, seed=17)

    def test_shared_fixture_has_insufficient_pairs_after_filtering(self):
        path = Path(__file__).parent / "fixtures" / "faf_mode_flows_sample.csv"
        with path.open(encoding="utf-8", newline="") as source:
            result = build_mode_labels(csv.DictReader(source), other_unknown_mode_codes=())
        with self.assertRaisesRegex(ValueError, "got 1"):
            split_labels(result.labels, seed=17)

    def test_two_pairs_supported_with_nonempty_partitions(self):
        split = split_labels(synthetic_labels()[:8], seed=17)
        self.assertEqual((len(split.train), len(split.holdout)), (4, 4))

    def test_fraction_that_empties_training_has_clear_error(self):
        with self.assertRaisesRegex(ValueError, "training partition would be empty"):
            split_labels(synthetic_labels()[:8], seed=17, holdout_fraction=0.9)

    def test_invalid_parameters(self):
        for fraction in (0, 1, -0.1, float("nan"), float("inf"), True, "0.2"):
            with self.subTest(fraction=fraction), self.assertRaises(ValueError):
                split_labels(synthetic_labels(), seed=17, holdout_fraction=fraction)
        for seed in (None, True, 1.5, "17"):
            with self.subTest(seed=seed), self.assertRaises(ValueError):
                split_labels(synthetic_labels(), seed=seed)


if __name__ == "__main__":
    unittest.main()
