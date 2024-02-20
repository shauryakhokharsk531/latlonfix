"""Text reports shared by the CLI commands."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence

from latlonfix.checks import CHECK_NAMES, Finding
from latlonfix.evaluate import TYPE_KEYS, Evaluation
from latlonfix.repair import AMBIGUOUS, PROPOSED, UNRESOLVED, Repair
from latlonfix.territories import TerritoryIndex

EXAMPLE_COUNT = 3


def check_counts(findings: Sequence[Finding]) -> dict[str, int]:
    counts = Counter(f.check for f in findings)
    return {name: counts.get(name, 0) for name in CHECK_NAMES}


def repair_counts(repairs: Sequence[Repair]) -> dict[str, int]:
    counts = Counter(r.status for r in repairs)
    return {s: counts.get(s, 0) for s in (PROPOSED, AMBIGUOUS, UNRESOLVED)}


def hypothesis_counts(repairs: Sequence[Repair]) -> list[tuple[str, int]]:
    """Proposed repairs per hypothesis, most used first (ties by name)."""
    counts = Counter(r.chosen.hypothesis for r in repairs if r.chosen is not None)
    return sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))


def example_repairs(repairs: Sequence[Repair]) -> list[Repair]:
    """First proposed repair (lowest asset id) of each of the most used hypotheses."""
    first: dict[str, Repair] = {}
    for r in sorted(repairs, key=lambda r: r.asset_id):
        if r.chosen is not None:
            first.setdefault(r.chosen.hypothesis, r)
    order = [name for name, _ in hypothesis_counts(repairs)]
    return [first[name] for name in order][:EXAMPLE_COUNT]


def _pct(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.3f}"


def format_check_counts(findings: Sequence[Finding]) -> list[str]:
    lines = ["Checks (assets flagged)"]
    for name, n in check_counts(findings).items():
        lines.append(f"  {name:<20} {n:>6}")
    return lines


def format_repair_counts(repairs: Sequence[Repair]) -> list[str]:
    counts = repair_counts(repairs)
    lines = [f"Repairs (assets outside their territory or out of range: {len(repairs)})"]
    lines.append(f"  proposed   {counts[PROPOSED]:>6}")
    for name, n in hypothesis_counts(repairs):
        lines.append(f"    {name:<16} {n:>6}")
    lines.append(f"  ambiguous  {counts[AMBIGUOUS]:>6}")
    lines.append(f"  unresolved {counts[UNRESOLVED]:>6}")
    return lines


def format_evaluation(ev: Evaluation) -> list[str]:
    recalls = ", ".join(f"{k} {_pct(ev.scores[k].recall)}" for k in TYPE_KEYS)
    lines = ["Evaluation against ground truth"]
    lines.append(f"  wrong repairs {ev.wrong_repairs} of {ev.proposed} proposed")
    lines.append(f"  repair recall: {recalls}")
    for key in TYPE_KEYS:
        s = ev.scores[key]
        lines.append(
            f"    {key:<18} planted {s.planted:>4}  undetectable {s.undetectable:>4}"
            f"  repaired {s.correct:>4}  ambiguous {s.ambiguous:>3}  unresolved {s.unresolved:>3}"
        )
    total = sum(ev.scores[k].undetectable for k in TYPE_KEYS)
    lines.append(
        f"  undetectable corruptions {total} (corrupted point still inside its stated territory;"
        " never repaired)"
    )
    for check, score in ev.check_scores.items():
        lines.append(
            f"  {check:<17} precision {_pct(score.precision)}  recall {_pct(score.recall)}"
        )
    return lines


def format_examples(repairs: Sequence[Repair], index: TerritoryIndex) -> list[str]:
    lines = ["Example repairs"]
    for r in example_repairs(repairs):
        c = r.chosen
        assert c is not None
        km = r.displacement_km
        moved = "n/a" if km is None else f"{km:.0f} km"
        lines.append(
            f"  {r.asset_id} {c.hypothesis}: ({r.observed_lat:.6f}, {r.observed_lon:.6f})"
            f" -> ({c.lat:.6f}, {c.lon:.6f}) in {r.territory_id}, moved {moved}"
        )
    if len(lines) == 1:
        lines.append("  none")
    return lines
