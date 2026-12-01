"""Reproducible train/holdout assignment by undirected state pair."""

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal
from math import ceil, isfinite
from random import Random

from freight.ml.grouping import assert_no_state_pair_overlap
from freight.ml.labels import ModeLabel


@dataclass(frozen=True)
class LabelSplit:
    train: tuple[ModeLabel, ...]
    holdout: tuple[ModeLabel, ...]


def split_labels(
    labels: Iterable[ModeLabel], *, seed: int, holdout_fraction: float = 0.2,
) -> LabelSplit:
    """Shuffle sorted unique pairs using a local RNG, never individual rows.

    Holdout pair count is ceil(pair_count * holdout_fraction). Both partitions
    must contain at least one pair. This is not a stratified split: class coverage
    must be checked by the downstream trainer, without retrying on the holdout.
    """
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError("seed must be an integer")
    if (isinstance(holdout_fraction, bool)
            or not isinstance(holdout_fraction, (int, float))
            or not isfinite(holdout_fraction) or not 0 < holdout_fraction < 1):
        raise ValueError("holdout_fraction must be finite and strictly between 0 and 1")
    ordered = tuple(sorted(labels, key=lambda label: (label.group_key, label.mode_code, label.share)))
    pairs = sorted({label.state_pair for label in ordered})
    count = len(pairs)
    if count < 2:
        raise ValueError(f"Need at least 2 undirected state pairs after label filtering; got {count}")
    # Interpret the public fraction's decimal spelling, avoiding e.g.
    # 50 * 0.14 == 7.000000000000001 in binary floating-point.
    holdout_count = ceil(Decimal(count) * Decimal(str(holdout_fraction)))
    if holdout_count >= count:
        raise ValueError(
            f"Insufficient state pairs ({count}) for holdout_fraction={holdout_fraction}: "
            "training partition would be empty"
        )
    Random(seed).shuffle(pairs)
    holdout_pairs = set(pairs[:holdout_count])
    split = LabelSplit(
        tuple(label for label in ordered if label.state_pair not in holdout_pairs),
        tuple(label for label in ordered if label.state_pair in holdout_pairs),
    )
    assert_no_state_pair_overlap({
        "train": (label.state_pair for label in split.train),
        "holdout": (label.state_pair for label in split.holdout),
    })
    return split
