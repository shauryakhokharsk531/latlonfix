"""Score checks and repairs against the generator's ground truth."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from latlonfix.checks import (
    CENTROID_GEOCODE,
    LOW_PRECISION,
    NULL_ISLAND,
    OUT_OF_RANGE,
    OUTSIDE_TERRITORY,
    Finding,
    flagged_ids,
)
from latlonfix.generate import (
    CENTROID_CLUSTER,
    DECIMAL_SHIFT,
    DROPPED_LON_SIGN,
    REPAIRABLE_KINDS,
    SWAP,
    TRUNCATED,
)
from latlonfix.generate import (
    NULL_ISLAND as TRUTH_NULL_ISLAND,
)
from latlonfix.registry import TruthRow
from latlonfix.repair import AMBIGUOUS, PROPOSED, UNRESOLVED, Repair

REPAIR_TOLERANCE = 1e-9

# (scored check, planted corruption it should find)
CHECK_TARGETS = (
    (NULL_ISLAND, TRUTH_NULL_ISLAND),
    (LOW_PRECISION, TRUNCATED),
    (CENTROID_GEOCODE, CENTROID_CLUSTER),
)


def type_key(row: TruthRow) -> str:
    """Scoring bucket for a repairable corruption: swaps are split by block."""
    return f"{SWAP}_{row.block}" if row.corruption == SWAP else row.corruption


TYPE_KEYS = (f"{SWAP}_west", f"{SWAP}_east", DROPPED_LON_SIGN, DECIMAL_SHIFT)


@dataclass(slots=True)
class TypeScore:
    planted: int = 0
    undetectable: int = 0  # no territory or range check fires, so no repair is attempted
    correct: int = 0
    wrong: int = 0
    ambiguous: int = 0
    unresolved: int = 0

    @property
    def detectable(self) -> int:
        return self.planted - self.undetectable

    @property
    def recall(self) -> float | None:
        """Share of detectable corruptions repaired to the planted original."""
        return self.correct / self.detectable if self.detectable else None


@dataclass(frozen=True, slots=True)
class CheckScore:
    true_positives: int
    false_positives: int
    false_negatives: int

    @property
    def precision(self) -> float | None:
        flagged = self.true_positives + self.false_positives
        return self.true_positives / flagged if flagged else None

    @property
    def recall(self) -> float | None:
        planted = self.true_positives + self.false_negatives
        return self.true_positives / planted if planted else None


@dataclass(slots=True)
class Evaluation:
    wrong_repairs: int = 0
    proposed: int = 0
    scores: dict[str, TypeScore] = field(default_factory=dict)
    check_scores: dict[str, CheckScore] = field(default_factory=dict)
    undetectable_ids: tuple[str, ...] = ()


def _matches(repair: Repair, truth: TruthRow) -> bool:
    chosen = repair.chosen
    if chosen is None or truth.lat is None or truth.lon is None:
        return False
    return (
        abs(chosen.lat - truth.lat) <= REPAIR_TOLERANCE
        and abs(chosen.lon - truth.lon) <= REPAIR_TOLERANCE
    )


def evaluate(
    truth: dict[str, TruthRow], findings: Sequence[Finding], repairs: Sequence[Repair]
) -> Evaluation:
    """A repair is wrong unless it restores the planted original within 1e-9 degrees."""
    result = Evaluation(scores={key: TypeScore() for key in TYPE_KEYS})
    by_asset = {r.asset_id: r for r in repairs}
    territory_flag = flagged_ids(findings, OUTSIDE_TERRITORY) | flagged_ids(findings, OUT_OF_RANGE)

    for r in repairs:
        if r.status == PROPOSED:
            result.proposed += 1
            row = truth.get(r.asset_id)
            if row is None or row.corruption not in REPAIRABLE_KINDS or not _matches(r, row):
                result.wrong_repairs += 1

    undetectable: list[str] = []
    for asset_id in sorted(truth):
        row = truth[asset_id]
        if row.corruption not in REPAIRABLE_KINDS:
            continue
        score = result.scores[type_key(row)]
        score.planted += 1
        if asset_id not in territory_flag:
            score.undetectable += 1
            undetectable.append(asset_id)
            continue
        repair = by_asset.get(asset_id)
        if repair is None or repair.status == UNRESOLVED:
            score.unresolved += 1
        elif repair.status == AMBIGUOUS:
            score.ambiguous += 1
        elif _matches(repair, row):
            score.correct += 1
        else:
            score.wrong += 1
    result.undetectable_ids = tuple(undetectable)

    for check, kind in CHECK_TARGETS:
        flagged = flagged_ids(findings, check)
        planted = {k for k, v in truth.items() if v.corruption == kind}
        result.check_scores[check] = CheckScore(
            len(flagged & planted), len(flagged - planted), len(planted - flagged)
        )
    return result
