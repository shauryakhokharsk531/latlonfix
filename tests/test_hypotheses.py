from __future__ import annotations

import random

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from latlonfix.hypotheses import HYPOTHESES, by_name

EXACT = {"negate_both", "negate_lat", "negate_lon", "swap", "swap_negate_lon"}
SCALED = {"lat_div10", "lat_x10", "lon_div10", "lon_x10"}


def _points(n: int = 1000) -> list[tuple[float, float]]:
    rng = random.Random(3)
    return [(rng.uniform(-90, 90), rng.uniform(-180, 180)) for _ in range(n)]


def test_registry_lists_nine_hypotheses_in_name_order():
    names = [h.name for h in HYPOTHESES]
    assert names == sorted(names)
    assert set(names) == EXACT | SCALED
    assert len(names) == 9


@pytest.mark.parametrize("h", HYPOTHESES, ids=lambda h: h.name)
def test_inverse_restores_original_for_1000_points(h):
    for lat, lon in _points():
        back = h.invert(*h.apply(lat, lon))
        again = h.apply(*h.invert(lat, lon))
        if h.name in EXACT:
            assert back == (lat, lon)
            assert again == (lat, lon)
        else:
            assert back == pytest.approx((lat, lon), abs=1e-12, rel=0)
            assert again == pytest.approx((lat, lon), abs=1e-12, rel=0)


@pytest.mark.parametrize("h", HYPOTHESES, ids=lambda h: h.name)
@settings(derandomize=True, max_examples=200, deadline=None)
@given(
    lat=st.floats(-90, 90, allow_nan=False),
    lon=st.floats(-180, 180, allow_nan=False),
)
def test_inverse_property(h, lat, lon):
    back = h.invert(*h.apply(lat, lon))
    assert back == pytest.approx((lat, lon), abs=1e-12, rel=0)


def test_each_transform_does_what_its_name_says():
    assert by_name("swap").apply(10.0, 20.0) == (20.0, 10.0)
    assert by_name("negate_lon").apply(10.0, 20.0) == (10.0, -20.0)
    assert by_name("negate_lat").apply(10.0, 20.0) == (-10.0, 20.0)
    assert by_name("negate_both").apply(10.0, 20.0) == (-10.0, -20.0)
    assert by_name("swap_negate_lon").apply(10.0, 20.0) == (20.0, -10.0)
    assert by_name("lon_x10").apply(3.5, 8.8) == (3.5, 88.0)
    assert by_name("lon_div10").apply(35.0, 88.0) == (35.0, 8.8)
    assert by_name("lat_x10").apply(3.5, 8.8) == (35.0, 8.8)
    assert by_name("lat_div10").apply(350.0, 8.8) == (35.0, 8.8)


def test_unknown_hypothesis_name():
    with pytest.raises(KeyError, match="unknown hypothesis"):
        by_name("rotate")
