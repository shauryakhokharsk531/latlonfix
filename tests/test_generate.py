from __future__ import annotations

from collections import Counter

import pytest

from latlonfix.generate import generate_registry, write_registry
from latlonfix.registry import decimal_places


def test_same_seed_gives_identical_registry_and_other_seed_differs():
    a = generate_registry(17, 2000)
    b = generate_registry(17, 2000)
    c = generate_registry(18, 2000)
    assert a == b
    assert a.assets != c.assets


def test_registry_shape_and_planted_counts(seed17):
    reg = seed17.registry
    assert len(reg.territories) == 24 and len(reg.assets) == 20000
    kinds = Counter(t.corruption for t in reg.truth)
    assert kinds == {
        "swap": 300,
        "dropped_lon_sign": 200,
        "decimal_shift": 100,
        "null_island": 60,
        "truncated": 160,
        "centroid_cluster": 120,
    }
    assert {a.asset_type for a in reg.assets} == {"pole", "meter", "cabinet", "hydrant"}


def test_clean_assets_are_inside_their_territory_with_six_decimals(seed17):
    planted = set(seed17.truth)
    clean = [a for a in seed17.source.assets if a.asset_id not in planted]
    assert len(clean) == 20000 - 940
    for a in clean[:3000]:
        assert seed17.index.contains(a.territory_id, a.lat, a.lon)
        assert decimal_places(a.lat_text) == 6 and decimal_places(a.lon_text) == 6


def test_dropped_signs_only_in_the_west_block(seed17):
    rows = [t for t in seed17.truth.values() if t.corruption == "dropped_lon_sign"]
    assert rows and all(t.block == "west" for t in rows)


def test_centroid_clusters_are_three_groups_of_forty(seed17):
    members = [t.asset_id for t in seed17.truth.values() if t.corruption == "centroid_cluster"]
    by_id = {a.asset_id: a for a in seed17.source.assets}
    groups = Counter((by_id[i].lat_text, by_id[i].lon_text) for i in members)
    assert sorted(groups.values()) == [40, 40, 40]


def test_planted_swaps_are_exact_swaps_of_the_original(seed17):
    by_id = {a.asset_id: a for a in seed17.source.assets}
    for t in seed17.truth.values():
        if t.corruption == "swap":
            a = by_id[t.asset_id]
            assert (a.lat, a.lon) == (t.lon, t.lat)


def test_write_registry_files(tmp_path):
    reg = generate_registry(17, 1500)
    paths = write_registry(reg, tmp_path / "out")
    assert set(paths) == {"assets", "territories", "truth"}
    header = paths["assets"].read_text(encoding="utf-8").splitlines()[0]
    assert header == "asset_id,asset_type,territory_id,latitude,longitude"
    assert paths["truth"].read_text(encoding="utf-8").startswith("asset_id,corruption,block")


def test_too_few_assets_is_rejected():
    with pytest.raises(ValueError, match="at least"):
        generate_registry(17, 10)
