"""Construct dominant-mode labels from canonical FAF rows using only the stdlib.

Inputs must already satisfy the warehouse scope (2022 domestic interstate FAF).
Other and Unknown codes are required configuration: use verified codes once A
has inspected the source dictionary. An explicit empty collection disables that
exclusion, which is useful for fixtures but is not a verified production setting.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Literal, NamedTuple

from freight.ml.grouping import StatePair, state_pair_key


class GroupKey(NamedTuple):
    year: int
    origin_fips: str
    destination_fips: str
    sctg2: str


@dataclass(frozen=True)
class ModeLabel:
    group_key: GroupKey
    mode_code: str
    share: float

    @property
    def state_pair(self) -> StatePair:
        return state_pair_key(self.group_key.origin_fips, self.group_key.destination_fips)


@dataclass(frozen=True)
class ExcludedGroup:
    group_key: GroupKey
    reason: Literal["zero_total_tonnage", "top_tonnage_tie", "other_and_unknown_dominant"]


@dataclass(frozen=True)
class LabelBuildResult:
    labels: tuple[ModeLabel, ...]
    exclusions: tuple[ExcludedGroup, ...]


def _code(value: object, name: str, *, two_digits: bool = False) -> str:
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValueError(f"{name} must be a nonempty string without surrounding whitespace")
    if two_digits and (len(value) != 2 or not value.isascii() or not value.isdigit()):
        raise ValueError(f"{name} must be a two-digit string")
    return value


def build_mode_labels(
    rows: Iterable[Mapping[str, object]],
    *,
    other_unknown_mode_codes: Iterable[str],
) -> LabelBuildResult:
    """Sum rows per mode, then emit labels and auditable group exclusions.

    Zero totals take precedence over ties; ties take precedence over an unknown
    winner. Decimal aggregation avoids binary-float artifacts for decimal input.
    Invalid or missing fields fail loudly instead of silently dropping data.
    Output is sorted by directed group key, independent of input row order.
    """
    if isinstance(other_unknown_mode_codes, str):
        raise ValueError("Pass a collection of Other and Unknown codes, not a string")
    unknown_codes = {_code(code, "Other and Unknown code") for code in other_unknown_mode_codes}
    totals: dict[GroupKey, dict[str, Decimal]] = {}
    for row in rows:
        year = row["year"]
        if isinstance(year, bool) or not isinstance(year, (int, str)):
            raise ValueError("year must be an integer or an integer string")
        try:
            year = int(year)
        except ValueError as exc:
            raise ValueError("year must be an integer or an integer string") from exc
        origin = _code(row["origin_fips"], "origin_fips", two_digits=True)
        destination = _code(row["destination_fips"], "destination_fips", two_digits=True)
        commodity = _code(row["sctg2"], "sctg2", two_digits=True)
        mode = _code(row["mode_code"], "mode_code")
        try:
            tonnage = Decimal(str(row["tonnage_thousand_tons"]))
        except InvalidOperation as exc:
            raise ValueError("tonnage must be finite and nonnegative") from exc
        if not tonnage.is_finite() or tonnage < 0:
            raise ValueError("tonnage must be finite and nonnegative")
        key = GroupKey(year, origin, destination, commodity)
        modes = totals.setdefault(key, {})
        modes[mode] = modes.get(mode, Decimal(0)) + tonnage

    labels = []
    exclusions = []
    for key, modes in sorted(totals.items()):
        total = sum(modes.values(), Decimal(0))
        if total == 0:
            exclusions.append(ExcludedGroup(key, "zero_total_tonnage"))
            continue
        maximum = max(modes.values())
        winners = [mode for mode, tonnage in modes.items() if tonnage == maximum]
        if len(winners) != 1:
            exclusions.append(ExcludedGroup(key, "top_tonnage_tie"))
        elif winners[0] in unknown_codes:
            exclusions.append(ExcludedGroup(key, "other_and_unknown_dominant"))
        else:
            labels.append(ModeLabel(key, winners[0], float(maximum / total)))
    return LabelBuildResult(tuple(labels), tuple(exclusions))
