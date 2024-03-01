from __future__ import annotations

import pytest
from conftest import make_asset

from latlonfix.repair import AMBIGUOUS, PROPOSED, UNRESOLVED, needs_repair, propose, repair_registry


@pytest.mark.parametrize(
    ("lat", "lon", "hypothesis", "expected"),
    [
        ("30.5", "-27.0", "negate_lon", (30.5, 27.0)),  # a dropped minus sign
        ("-30.5", "27.0", "negate_lat", (30.5, 27.0)),
        ("-30.5", "-27.0", "negate_both", (30.5, 27.0)),
        ("31.0", "2.7", "lon_x10", (31.0, 27.0)),
        ("3.1", "27.0", "lat_x10", (31.0, 27.0)),
        ("310.0", "27.0", "lat_div10", (31.0, 27.0)),
        ("31.0", "270.0", "lon_div10", (31.0, 27.0)),
        ("27.0", "31.0", "swap", (31.0, 27.0)),
        ("-27.0", "31.0", "swap_negate_lon", (31.0, 27.0)),
    ],
)
def test_single_hypothesis_is_proposed(rect_index, lat, lon, hypothesis, expected):
    r = propose(make_asset("A1", "RC", lat, lon), rect_index)
    assert r.status == PROPOSED
    assert r.chosen is not None and r.chosen.hypothesis == hypothesis
    assert (r.chosen.lat, r.chosen.lon) == pytest.approx(expected)


def test_asset_inside_its_territory_is_not_a_repair_candidate(rect_index):
    asset = make_asset("A1", "RC", "30.0", "27.0")
    assert not needs_repair(asset, rect_index)
    assert repair_registry([asset], rect_index) == []


def test_two_different_points_inside_is_ambiguous_in_name_order(square_index):
    # (-30, 28): negate_lat gives (30, 28) and swap_negate_lon gives (28, 30), both inside
    r = propose(make_asset("A1", "SQ", "-30.0", "28.0"), square_index)
    assert r.status == AMBIGUOUS
    assert [c.hypothesis for c in r.candidates] == ["negate_lat", "swap_negate_lon"]
    assert [(c.lat, c.lon) for c in r.candidates] == [(30.0, 28.0), (28.0, 30.0)]
    assert r.chosen is None and r.displacement_km is None


def test_hypotheses_landing_on_the_same_point_are_one_repair(square_index):
    # (-30, 30): negate_lat and swap_negate_lon both give (30, 30), so there is no conflict
    r = propose(make_asset("A1", "SQ", "-30.0", "30.0"), square_index)
    assert r.status == PROPOSED
    assert [(c.hypothesis, c.lat, c.lon) for c in r.candidates] == [("negate_lat", 30.0, 30.0)]
    assert r.chosen == r.candidates[0]


def test_no_hypothesis_inside_is_unresolved(square_index):
    r = propose(make_asset("A1", "SQ", "60.0", "-120.0"), square_index)
    assert r.status == UNRESOLVED and r.candidates == ()


def test_null_island_is_unresolved(square_index):
    asset = make_asset("A1", "SQ", "0.000000", "0.000000")
    assert needs_repair(asset, square_index)
    assert propose(asset, square_index).status == UNRESOLVED


def test_unknown_territory_is_unresolved(square_index):
    r = propose(make_asset("A1", "NOPE", "-30.0", "31.0"), square_index)
    assert r.status == UNRESOLVED


def test_candidates_out_of_range_are_never_proposed(square_index):
    # lon_x10 of 20.0 is 200: outside both the range and the territory
    r = propose(make_asset("A1", "SQ", "30.0", "20.0"), square_index)
    assert all(c.hypothesis != "lon_x10" for c in r.candidates)


def test_repair_registry_covers_only_assets_needing_repair(square_index):
    assets = [
        make_asset("A1", "SQ", "30.0", "30.0"),
        make_asset("A2", "SQ", "30.0", "-30.0"),
        make_asset("A3", "SQ", "350.0", "30.0"),
    ]
    repairs = repair_registry(assets, square_index)
    assert [r.asset_id for r in repairs] == ["A2", "A3"]
    assert [r.status for r in repairs] == [PROPOSED, PROPOSED]


def test_displacement_uses_haversine(square_index):
    r = propose(make_asset("A1", "SQ", "30.0", "-30.0"), square_index)
    # hav = cos(30)^2 sin(30)^2 = 0.1875; 2 R asin(sqrt(hav))
    assert r.displacement_km == pytest.approx(5706.3, abs=0.1)
