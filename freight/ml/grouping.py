"""State-pair grouping and leakage checks, without assigning data partitions."""

from collections.abc import Iterable, Mapping
from itertools import combinations

StatePair = tuple[str, str]


def state_pair_key(origin_fips: str, destination_fips: str) -> StatePair:
    """Keep FIPS strings intact and group both directions under one key."""
    for code in (origin_fips, destination_fips):
        if not isinstance(code, str) or len(code) != 2 or not code.isascii() or not code.isdigit():
            raise ValueError("State FIPS must be two-digit strings")
    return tuple(sorted((origin_fips, destination_fips)))


def assert_no_state_pair_overlap(
    partitions: Mapping[str, Iterable[StatePair]],
) -> None:
    """Raise if any undirected pair occurs in multiple named partitions.

    Accept directed pairs too, normalizing them defensively. Callers must pass
    every observation's pair, across all commodities and years. This checks an
    assignment; it does not create a split or establish evaluation sufficiency.
    """
    groups = {
        name: {state_pair_key(*pair) for pair in pairs}
        for name, pairs in partitions.items()
    }
    for left, right in combinations(groups, 2):
        overlap = groups[left] & groups[right]
        if overlap:
            raise ValueError(
                f"State-pair overlap between {left!r} and {right!r}: {sorted(overlap)!r}"
            )
