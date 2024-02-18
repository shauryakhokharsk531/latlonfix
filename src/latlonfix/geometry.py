"""Planar geometry on (x, y) = (longitude, latitude) plus great-circle distance.

Boundary semantics are explicit: a point lying exactly on an edge or on a vertex of a polygon is
*inside*. "Exactly" means the floating-point cross product is zero, so the rule is reliable for
coordinates that are exactly representable (hand fixtures, axis-aligned edges, edge midpoints) and
is the documented behaviour for everything else.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

Point = tuple[float, float]
BBox = tuple[float, float, float, float]  # min_x, min_y, max_x, max_y

EARTH_RADIUS_KM = 6371.0088


def open_ring(ring: Sequence[Point]) -> list[Point]:
    """Return the vertices without the repeated closing vertex GeoJSON rings carry."""
    pts = [(float(x), float(y)) for x, y in ring]
    if len(pts) > 1 and pts[0] == pts[-1]:
        pts.pop()
    if len(pts) < 3:
        raise ValueError("a polygon ring needs at least 3 distinct vertices")
    return pts


def on_segment(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> bool:
    """True when (px, py) lies on the closed segment a-b (endpoints included)."""
    cross = (bx - ax) * (py - ay) - (by - ay) * (px - ax)
    if cross != 0:
        return False
    return min(ax, bx) <= px <= max(ax, bx) and min(ay, by) <= py <= max(ay, by)


def point_in_polygon(x: float, y: float, ring: Sequence[Point]) -> bool:
    """Ray casting with the boundary counted as inside.

    The ray runs towards +x. Each edge uses the half-open rule ``(yi > y) != (yj > y)``, so a ray
    that passes exactly through a vertex is counted once for the pair of edges meeting there, and
    a horizontal edge on the ray is never counted.
    """
    pts = open_ring(ring)
    inside = False
    xj, yj = pts[-1]
    for xi, yi in pts:
        if on_segment(x, y, xj, yj, xi, yi):
            return True
        if (yi > y) != (yj > y):
            x_cross = xj + (y - yj) * (xi - xj) / (yi - yj)
            if x < x_cross:
                inside = not inside
        xj, yj = xi, yi
    return inside


def bounding_box(ring: Sequence[Point]) -> BBox:
    pts = open_ring(ring)
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def in_bbox(x: float, y: float, box: BBox) -> bool:
    return box[0] <= x <= box[2] and box[1] <= y <= box[3]


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in kilometres on a sphere of mean Earth radius."""
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dphi = p2 - p1
    dlmb = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(a)))


def polygon_centroid(ring: Sequence[Point]) -> Point:
    """Area-weighted centroid (shoelace). A zero-area ring falls back to the vertex mean."""
    pts = open_ring(ring)
    ox, oy = pts[0]  # work relative to the first vertex to limit cancellation error
    shifted = [(x - ox, y - oy) for x, y in pts]
    area2 = 0.0
    cx = 0.0
    cy = 0.0
    n = len(shifted)
    for i in range(n):
        x0, y0 = shifted[i]
        x1, y1 = shifted[(i + 1) % n]
        w = x0 * y1 - x1 * y0
        area2 += w
        cx += (x0 + x1) * w
        cy += (y0 + y1) * w
    if area2 == 0:
        return sum(p[0] for p in pts) / n, sum(p[1] for p in pts) / n
    return ox + cx / (3 * area2), oy + cy / (3 * area2)
