from __future__ import annotations

from conftest import make_asset

from latlonfix.checks import (
    CENTROID_GEOCODE,
    CHECK_NAMES,
    LOW_PRECISION,
    NULL_ISLAND,
    OUT_OF_RANGE,
    OUTSIDE_TERRITORY,
    SHARED_COORDINATES,
    flagged_ids,
    run_checks,
)
from latlonfix.territories import Territory, TerritoryIndex


def _checks_for(assets, index):
    findings = run_checks(assets, index)
    return {
        a.asset_id: sorted(f.check for f in findings if f.asset_id == a.asset_id) for a in assets
    }


def test_clean_asset_has_no_findings(square_index):
    a = make_asset("A1", "SQ", "30.123456", "31.654321")
    assert run_checks([a], square_index) == []


def test_null_island_and_outside_territory(square_index):
    a = make_asset("A1", "SQ", "0.000000", "0.000000")
    assert _checks_for([a], square_index) == {"A1": [NULL_ISLAND, OUTSIDE_TERRITORY]}


def test_out_of_range_values(square_index):
    assets = [
        make_asset("A1", "SQ", "350.123456", "30.123456"),
        make_asset("A2", "SQ", "30.123456", "-181.000001"),
        make_asset("A3", "SQ", "90.000000", "180.000000"),  # boundary values are valid
    ]
    found = run_checks(assets, square_index)
    assert flagged_ids(found, OUT_OF_RANGE) == {"A1", "A2"}


def test_unknown_territory_counts_as_outside(square_index):
    a = make_asset("A1", "NOPE", "30.123456", "30.123456")
    (f,) = run_checks([a], square_index)
    assert f.check == OUTSIDE_TERRITORY and "not in the registry" in f.detail


def test_territory_boundary_counts_as_inside(square_index):
    on_edge = make_asset("A1", "SQ", "25.000000", "30.000000")
    on_vertex = make_asset("A2", "SQ", "35.000000", "35.000000")
    just_out = make_asset("A3", "SQ", "35.000001", "30.000000")
    found = run_checks([on_edge, on_vertex, just_out], square_index)
    assert flagged_ids(found, OUTSIDE_TERRITORY) == {"A3"}


def test_low_precision_counts_text_not_float(square_index):
    assets = [
        make_asset("A1", "SQ", "30.120000", "31.250000"),  # six places of text, two significant
        make_asset("A2", "SQ", "30.12", "31.25"),
        make_asset("A3", "SQ", "30", "31"),
        make_asset("A4", "SQ", "30.12", "31.250001"),  # one coordinate precise enough
        make_asset("A5", "SQ", "30.123", "31.25"),
    ]
    found = run_checks(assets, square_index)
    assert flagged_ids(found, LOW_PRECISION) == {"A2", "A3"}


def _hex_index() -> TerritoryIndex:
    ring = [(10.0, 20.0), (14.0, 20.0), (14.0, 24.0), (10.0, 24.0)]
    return TerritoryIndex([Territory.create("C", "C", "west", ring)])  # centroid (12, 22)


def test_centroid_geocode_needs_five_assets_at_one_point():
    idx = _hex_index()
    four = [make_asset(f"A{i}", "C", "22.000000", "12.000000") for i in range(4)]
    assert flagged_ids(run_checks(four, idx), CENTROID_GEOCODE) == set()
    five = four + [make_asset("A9", "C", "22.000000", "12.000000")]
    assert flagged_ids(run_checks(five, idx), CENTROID_GEOCODE) == {a.asset_id for a in five}


def test_centroid_geocode_tolerance_is_one_microdegree():
    idx = _hex_index()
    near = [make_asset(f"N{i}", "C", "22.000001", "12.000000") for i in range(5)]
    far = [make_asset(f"F{i}", "C", "22.000003", "12.000000") for i in range(5)]
    found = run_checks(near + far, idx)
    assert flagged_ids(found, CENTROID_GEOCODE) == {a.asset_id for a in near}


def test_five_assets_at_a_non_centroid_point_are_not_a_centroid_cluster():
    idx = _hex_index()
    same = [make_asset(f"A{i}", "C", "21.000000", "11.000000") for i in range(6)]
    assert flagged_ids(run_checks(same, idx), CENTROID_GEOCODE) == set()


def test_shared_coordinates_across_types(square_index):
    a = make_asset("A1", "SQ", "30.111111", "30.222222", "pole")
    b = make_asset("A2", "SQ", "30.111111", "30.222222", "meter")
    c = make_asset("A3", "SQ", "30.333333", "30.444444", "pole")
    d = make_asset("A4", "SQ", "30.333333", "30.444444", "pole")  # same type: not flagged
    found = run_checks([a, b, c, d], square_index)
    assert flagged_ids(found, SHARED_COORDINATES) == {"A1", "A2"}


def test_findings_are_sorted_by_check_order_then_asset_id(square_index):
    assets = [
        make_asset("A2", "SQ", "0.000000", "0.000000"),
        make_asset("A1", "SQ", "0.000000", "0.000000"),
        make_asset("A3", "SQ", "30.5", "30.5"),
    ]
    found = run_checks(assets, square_index)
    keys = [(CHECK_NAMES.index(f.check), f.asset_id) for f in found]
    assert keys == sorted(keys)
    assert [f.check for f in found][:2] == [NULL_ISLAND, NULL_ISLAND]
