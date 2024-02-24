"""Acceptance tests on the seed-17 registry."""

from __future__ import annotations

from conftest import make_asset

from latlonfix.checks import (
    CENTROID_GEOCODE,
    LOW_PRECISION,
    NULL_ISLAND,
    OUT_OF_RANGE,
    flagged_ids,
    run_checks,
)
from latlonfix.evaluate import evaluate
from latlonfix.repair import AMBIGUOUS, PROPOSED, UNRESOLVED, propose, repair_registry


def _truth_ids(seed17, kind):
    return {k for k, v in seed17.truth.items() if v.corruption == kind}


def test_null_island_flags_exactly_the_planted_zero_zero_rows(seed17):
    planted = _truth_ids(seed17, "null_island")
    assert len(planted) == 60
    assert flagged_ids(seed17.findings, NULL_ISLAND) == planted


def test_out_of_range_flags_nothing_on_the_seed_registry(seed17):
    # every planted corruption on this registry stays inside +-90 / +-180
    assert flagged_ids(seed17.findings, OUT_OF_RANGE) == set()


def test_zero_wrong_repairs_and_every_proposal_equals_the_original(seed17):
    proposed = [r for r in seed17.repairs if r.status == PROPOSED]
    assert len(proposed) == 576
    for r in proposed:
        row = seed17.truth[r.asset_id]
        assert abs(r.chosen.lat - row.lat) <= 1e-9
        assert abs(r.chosen.lon - row.lon) <= 1e-9
    ev = evaluate(seed17.truth, seed17.findings, seed17.repairs)
    assert ev.wrong_repairs == 0
    assert all(s.wrong == 0 for s in ev.scores.values())


def test_recall_for_western_swaps_and_dropped_signs(seed17):
    ev = evaluate(seed17.truth, seed17.findings, seed17.repairs)
    assert ev.scores["swap_west"].planted == 203
    assert ev.scores["swap_west"].recall >= 0.95
    assert ev.scores["dropped_lon_sign"].planted == 200
    assert ev.scores["dropped_lon_sign"].recall >= 0.95
    assert ev.scores["decimal_shift"].recall >= 0.95


def test_east_swaps_inside_their_territory_are_undetectable_and_never_repaired(seed17):
    ev = evaluate(seed17.truth, seed17.findings, seed17.repairs)
    hidden = set(ev.undetectable_ids)
    assert len(hidden) == ev.scores["swap_east"].undetectable == 24
    assert all(
        seed17.truth[i].corruption == "swap" and seed17.truth[i].block == "east" for i in hidden
    )
    by_id = {a.asset_id: a for a in seed17.source.assets}
    for asset_id in hidden:
        assert seed17.index.contains(
            by_id[asset_id].territory_id, by_id[asset_id].lat, by_id[asset_id].lon
        )
    assert hidden.isdisjoint(r.asset_id for r in seed17.repairs)
    assert hidden.isdisjoint(f.asset_id for f in seed17.findings if f.check != "shared_coordinates")


def test_centroid_clusters_found_with_high_precision(seed17):
    planted = _truth_ids(seed17, "centroid_cluster")
    flagged = flagged_ids(seed17.findings, CENTROID_GEOCODE)
    assert len(planted) == 120
    assert len(flagged & planted) / len(flagged) >= 0.98
    assert planted <= flagged


def test_low_precision_flags_exactly_the_truncated_rows(seed17):
    assert flagged_ids(seed17.findings, LOW_PRECISION) == _truth_ids(seed17, "truncated")


def test_decimal_text_rule_from_the_registry_text():
    idx_assets = [
        make_asset("A1", "X", "35.120000", "35.120000"),
        make_asset("A2", "X", "35.12", "35.12"),
    ]
    from latlonfix.registry import decimal_places

    assert [decimal_places(a.lat_text) for a in idx_assets] == [6, 2]


def test_ambiguous_fixture_lists_both_candidates_in_name_order(square_index):
    r = propose(make_asset("A1", "SQ", "-30.0", "28.0"), square_index)
    assert r.status == AMBIGUOUS
    assert [c.hypothesis for c in r.candidates] == ["negate_lat", "swap_negate_lon"]
    assert (r.candidates[0].lat, r.candidates[0].lon) != (r.candidates[1].lat, r.candidates[1].lon)


def test_unresolved_only_for_null_island_on_the_seed_registry(seed17):
    unresolved = {r.asset_id for r in seed17.repairs if r.status == UNRESOLVED}
    assert unresolved == _truth_ids(seed17, "null_island")
    assert not any(r.status == AMBIGUOUS for r in seed17.repairs)


def test_checks_and_repairs_are_deterministic(seed17):
    again = run_checks(seed17.source.assets, seed17.index)
    assert again == seed17.findings
    assert repair_registry(seed17.source.assets, seed17.index) == seed17.repairs
