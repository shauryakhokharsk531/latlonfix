"""Service territories: GeoJSON loading and a territory index.

The index offers a by-id ``contains`` (what the checks and repairs use) and a grid-bucket ``locate``
that finds which territories hold a point.
"""

from __future__ import annotations

import json
import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import Any

from latlonfix.geometry import (
    BBox,
    Point,
    bounding_box,
    in_bbox,
    open_ring,
    point_in_polygon,
    polygon_centroid,
)

BUNDLED_NAME = "territories.geojson"
DEFAULT_CELL_DEG = 0.5


@dataclass(frozen=True, slots=True)
class Territory:
    id: str
    name: str
    block: str
    ring: tuple[Point, ...]  # (lon, lat), open ring
    bbox: BBox
    centroid: Point  # (lon, lat)

    @classmethod
    def create(cls, id: str, name: str, block: str, ring: Sequence[Point]) -> Territory:
        pts = tuple(open_ring(ring))
        return cls(id, name, block, pts, bounding_box(pts), polygon_centroid(pts))

    def contains(self, lat: float, lon: float) -> bool:
        return in_bbox(lon, lat, self.bbox) and point_in_polygon(lon, lat, self.ring)

    @property
    def centroid_lat(self) -> float:
        return self.centroid[1]

    @property
    def centroid_lon(self) -> float:
        return self.centroid[0]


def territories_to_geojson(territories: Iterable[Territory]) -> dict[str, Any]:
    features = []
    for t in territories:
        ring = [[x, y] for x, y in t.ring]
        ring.append(list(ring[0]))
        features.append(
            {
                "type": "Feature",
                "properties": {"id": t.id, "name": t.name, "block": t.block},
                "geometry": {"type": "Polygon", "coordinates": [ring]},
            }
        )
    return {"type": "FeatureCollection", "features": features}


def territories_from_geojson(doc: dict[str, Any]) -> list[Territory]:
    if doc.get("type") != "FeatureCollection":
        raise ValueError("territories GeoJSON must be a FeatureCollection")
    out: list[Territory] = []
    seen: set[str] = set()
    for i, feature in enumerate(doc.get("features", [])):
        geometry = feature.get("geometry") or {}
        if geometry.get("type") != "Polygon":
            raise ValueError(f"feature {i}: only Polygon geometries are supported")
        rings = geometry["coordinates"]
        if len(rings) != 1:
            raise ValueError(f"feature {i}: polygons with holes are not supported")
        props = feature.get("properties") or {}
        tid = str(props.get("id", ""))
        if not tid:
            raise ValueError(f"feature {i}: missing properties.id")
        if tid in seen:
            raise ValueError(f"duplicate territory id {tid!r}")
        seen.add(tid)
        ring = [(float(x), float(y)) for x, y in rings[0]]
        out.append(
            Territory.create(tid, str(props.get("name", tid)), str(props.get("block", "")), ring)
        )
    return out


def load_territories(path: str | Path | None = None) -> list[Territory]:
    """Load territories from a GeoJSON file, or the bundled set when ``path`` is None."""
    if path is None:
        text = resources.files("latlonfix").joinpath("data", BUNDLED_NAME).read_text("utf-8")
    else:
        text = Path(path).read_text("utf-8")
    return territories_from_geojson(json.loads(text))


class TerritoryIndex:
    """Territory lookup by id, plus a grid-bucket point query.

    ``contains`` (the stated-territory test used by checks and repairs) is a dict lookup and does
    not touch the grid. ``locate`` is the only user of the grid: a bucket lists the territories
    whose bounding box touches it, so a point query only runs the exact polygon test against the few
    territories registered in its own bucket.
    """

    def __init__(self, territories: Iterable[Territory], cell_deg: float = DEFAULT_CELL_DEG):
        if cell_deg <= 0:
            raise ValueError("cell_deg must be positive")
        self._cell = cell_deg
        self._by_id: dict[str, Territory] = {}
        self._buckets: dict[tuple[int, int], list[str]] = {}
        for t in territories:
            if t.id in self._by_id:
                raise ValueError(f"duplicate territory id {t.id!r}")
            self._by_id[t.id] = t
            x0, y0, x1, y1 = t.bbox
            for cx in range(self._key(x0), self._key(x1) + 1):
                for cy in range(self._key(y0), self._key(y1) + 1):
                    self._buckets.setdefault((cx, cy), []).append(t.id)

    def _key(self, v: float) -> int:
        return math.floor(v / self._cell)

    def __len__(self) -> int:
        return len(self._by_id)

    def __contains__(self, territory_id: object) -> bool:
        return territory_id in self._by_id

    def get(self, territory_id: str) -> Territory:
        return self._by_id[territory_id]

    def territories(self) -> list[Territory]:
        return [self._by_id[k] for k in sorted(self._by_id)]

    def bucket_count(self) -> int:
        return len(self._buckets)

    def contains(self, territory_id: str, lat: float, lon: float) -> bool:
        """Is the point inside (or on the boundary of) the given territory? Unknown id: False."""
        t = self._by_id.get(territory_id)
        return t is not None and t.contains(lat, lon)

    def locate(self, lat: float, lon: float) -> list[str]:
        """Ids of every territory containing the point, sorted."""
        ids = self._buckets.get((self._key(lon), self._key(lat)), ())
        return sorted(tid for tid in ids if self._by_id[tid].contains(lat, lon))
