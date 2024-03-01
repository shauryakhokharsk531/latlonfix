from __future__ import annotations

import json
from pathlib import Path

import pytest

from latlonfix.generate import make_territories
from latlonfix.territories import (
    Territory,
    TerritoryIndex,
    load_territories,
    territories_from_geojson,
    territories_to_geojson,
)


def test_bundled_geojson_is_the_seed_17_territory_set():
    bundled = load_territories()
    generated = make_territories(17)
    assert [t.id for t in bundled] == [t.id for t in generated]
    assert all(a.ring == b.ring for a, b in zip(bundled, generated, strict=True))


def test_bundled_territories_are_24_star_shapes_in_two_blocks():
    ts = load_territories()
    assert len(ts) == 24
    assert sum(t.block == "west" for t in ts) == 16
    assert sum(t.block == "east" for t in ts) == 8
    assert all(8 <= len(t.ring) <= 16 for t in ts)
    for t in ts:
        x0, y0, x1, y1 = t.bbox
        if t.block == "west":
            assert 30 <= y0 and y1 <= 40 and -90 <= x0 and x1 <= -80
        else:
            assert 40 <= y0 and y1 <= 46 and 40 <= x0 and x1 <= 46


def test_territories_do_not_overlap_and_some_straddle_the_diagonal():
    ts = load_territories()
    for i, a in enumerate(ts):
        for b in ts[i + 1 :]:
            ax0, ay0, ax1, ay1 = a.bbox
            bx0, by0, bx1, by1 = b.bbox
            overlap = ax0 <= bx1 and bx0 <= ax1 and ay0 <= by1 and by0 <= ay1
            assert not overlap, (a.id, b.id)
    east = [t for t in ts if t.block == "east"]
    assert len([t for t in east if _crosses_diagonal(t)]) >= 3


def _crosses_diagonal(t: Territory) -> bool:
    signs = {(lat > lon) - (lat < lon) for lon, lat in t.ring}
    return 1 in signs and -1 in signs


def test_centroids_lie_inside_their_territories():
    for t in load_territories():
        assert t.contains(t.centroid_lat, t.centroid_lon), t.id


def test_geojson_round_trip_and_closed_ring():
    ts = load_territories()
    doc = territories_to_geojson(ts)
    ring = doc["features"][0]["geometry"]["coordinates"][0]
    assert ring[0] == ring[-1]
    back = territories_from_geojson(json.loads(json.dumps(doc)))
    assert [t.ring for t in back] == [t.ring for t in ts]


def test_load_from_path(tmp_path: Path):
    path = tmp_path / "t.geojson"
    path.write_text(json.dumps(territories_to_geojson(make_territories(5))), encoding="utf-8")
    assert len(load_territories(path)) == 24


@pytest.mark.parametrize(
    ("doc", "message"),
    [
        ({"type": "Feature"}, "FeatureCollection"),
        (
            {"type": "FeatureCollection", "features": [{"geometry": {"type": "Point"}}]},
            "Polygon",
        ),
        (
            {
                "type": "FeatureCollection",
                "features": [
                    {
                        "properties": {},
                        "geometry": {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1]]]},
                    }
                ],
            },
            "properties.id",
        ),
    ],
)
def test_malformed_geojson_is_rejected(doc, message):
    with pytest.raises(ValueError, match=message):
        territories_from_geojson(doc)


def test_index_agrees_with_brute_force_over_a_grid():
    ts = load_territories()
    index = TerritoryIndex(ts)
    assert len(index) == 24
    checked = 0
    for lat10 in range(290, 470, 3):
        for lon10 in range(-910, 470, 7):
            lat, lon = lat10 / 10, lon10 / 10
            brute = sorted(t.id for t in ts if t.contains(lat, lon))
            assert index.locate(lat, lon) == brute
            checked += 1
    assert checked > 5000


def test_index_buckets_prune_candidates():
    ts = load_territories()
    index = TerritoryIndex(ts, cell_deg=0.5)
    assert index.bucket_count() > len(ts)
    assert index.locate(0.0, 0.0) == []


def test_index_contains_unknown_id_is_false(square_index):
    assert square_index.contains("SQ", 30.0, 30.0)
    assert not square_index.contains("NOPE", 30.0, 30.0)
    assert "SQ" in square_index and "NOPE" not in square_index


def test_index_rejects_duplicates_and_bad_cell():
    t = Territory.create("A", "A", "west", [(0, 0), (1, 0), (1, 1)])
    with pytest.raises(ValueError, match="duplicate"):
        TerritoryIndex([t, t])
    with pytest.raises(ValueError, match="positive"):
        TerritoryIndex([t], cell_deg=0)
