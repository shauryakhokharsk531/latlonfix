from __future__ import annotations

import math

import pytest

from latlonfix.geometry import (
    bounding_box,
    haversine_km,
    in_bbox,
    point_in_polygon,
    polygon_centroid,
)

SQUARE = [(0.0, 0.0), (4.0, 0.0), (4.0, 4.0), (0.0, 4.0)]
L_SHAPE = [(0.0, 0.0), (4.0, 0.0), (4.0, 2.0), (2.0, 2.0), (2.0, 4.0), (0.0, 4.0)]


@pytest.mark.parametrize(
    ("x", "y", "expected"),
    [
        (2.0, 2.0, True),  # interior
        (5.0, 2.0, False),  # right of the square
        (-1.0, 2.0, False),
        (2.0, 4.5, False),
        (0.0, 0.0, True),  # vertex
        (4.0, 4.0, True),  # vertex
        (2.0, 0.0, True),  # bottom edge
        (4.0, 2.0, True),  # right edge
        (0.0, 3.0, True),  # left edge
    ],
)
def test_square_interior_exterior_vertex_edge(x, y, expected):
    assert point_in_polygon(x, y, SQUARE) is expected


def test_closed_ring_gives_same_answers_as_open_ring():
    closed = [*SQUARE, SQUARE[0]]
    for x, y in [(2.0, 2.0), (5.0, 5.0), (4.0, 2.0)]:
        assert point_in_polygon(x, y, closed) == point_in_polygon(x, y, SQUARE)


@pytest.mark.parametrize(
    ("x", "y", "expected"),
    [
        (1.0, 1.0, True),  # in the corner of the L
        (3.0, 1.0, True),  # in the horizontal arm
        (1.0, 3.0, True),  # in the vertical arm
        (3.0, 3.0, False),  # in the notch of the L
        (2.0, 2.0, True),  # the reflex vertex
        (3.0, 2.0, True),  # on the inner horizontal edge
        (2.0, 3.0, True),  # on the inner vertical edge
        (4.0, 1.0, True),  # outer edge
        (4.0, 3.0, False),  # right of the notch, above the arm
        (5.0, 1.0, False),
    ],
)
def test_concave_l_shape(x, y, expected):
    assert point_in_polygon(x, y, L_SHAPE) is expected


def test_ray_through_vertex_counts_once():
    # The horizontal ray from (-1, 2) passes exactly through the reflex vertex (2, 2) and along
    # the edge (4, 2)-(2, 2). Counted correctly the point is outside (two crossings) ...
    assert point_in_polygon(-1.0, 2.0, L_SHAPE) is False
    # ... and from (1, 2) the same vertex is crossed once, so the point is inside.
    assert point_in_polygon(1.0, 2.0, L_SHAPE) is True


def test_ray_through_vertex_of_a_diamond():
    diamond = [(0.0, -2.0), (2.0, 0.0), (0.0, 2.0), (-2.0, 0.0)]
    # the ray at y=0 hits the right vertex (2, 0) and, from the left, the left vertex (-2, 0)
    assert point_in_polygon(-3.0, 0.0, diamond) is False
    assert point_in_polygon(0.0, 0.0, diamond) is True
    assert point_in_polygon(3.0, 0.0, diamond) is False


def test_degenerate_ring_is_rejected():
    with pytest.raises(ValueError, match="at least 3"):
        point_in_polygon(0.0, 0.0, [(0.0, 0.0), (1.0, 1.0)])


def test_bounding_box():
    assert bounding_box(L_SHAPE) == (0.0, 0.0, 4.0, 4.0)
    assert in_bbox(4.0, 4.0, (0.0, 0.0, 4.0, 4.0))
    assert not in_bbox(4.1, 1.0, (0.0, 0.0, 4.0, 4.0))


def test_haversine_known_distances():
    assert haversine_km(10.0, 20.0, 10.0, 20.0) == 0.0
    # one degree of latitude is about 111.2 km
    assert haversine_km(0.0, 0.0, 1.0, 0.0) == pytest.approx(111.195, abs=0.01)
    # a quarter of the equator
    assert haversine_km(0.0, 0.0, 0.0, 90.0) == pytest.approx(math.pi / 2 * 6371.0088, rel=1e-12)
    # antipodes
    assert haversine_km(0.0, 0.0, 0.0, 180.0) == pytest.approx(math.pi * 6371.0088, rel=1e-12)
    assert haversine_km(48.0, 2.0, 51.0, 0.0) == haversine_km(51.0, 0.0, 48.0, 2.0)


def test_centroid_of_rectangle_and_triangle():
    assert polygon_centroid([(0.0, 0.0), (6.0, 0.0), (6.0, 2.0), (0.0, 2.0)]) == (3.0, 1.0)
    cx, cy = polygon_centroid([(0.0, 0.0), (6.0, 0.0), (0.0, 3.0)])
    assert (cx, cy) == (pytest.approx(2.0), pytest.approx(1.0))


def test_centroid_is_area_weighted_not_vertex_mean():
    cx, cy = polygon_centroid(L_SHAPE)
    # L area 12: lower rectangle 8 centred (2, 1), upper square 4 centred (1, 3)
    assert cx == pytest.approx((8 * 2 + 4 * 1) / 12)
    assert cy == pytest.approx((8 * 1 + 4 * 3) / 12)
    vertex_mean = (sum(p[0] for p in L_SHAPE) / 6, sum(p[1] for p in L_SHAPE) / 6)
    assert (cx, cy) != vertex_mean


def test_centroid_is_independent_of_winding_and_start_vertex():
    rotated = L_SHAPE[2:] + L_SHAPE[:2]
    a = polygon_centroid(L_SHAPE)
    assert polygon_centroid(rotated) == pytest.approx(a)
    assert polygon_centroid(list(reversed(L_SHAPE))) == pytest.approx(a)


def test_zero_area_ring_centroid_falls_back_to_vertex_mean():
    assert polygon_centroid([(0.0, 0.0), (2.0, 2.0), (4.0, 4.0)]) == (2.0, 2.0)
