"""Seeded synthetic registry with planted corruptions and ground truth.

Territories are star-shaped polygons, one per grid cell, each inside a circle that fits its cell,
so they cannot overlap. Sixteen sit in a western block (lat 30-40, lon -90 to -80; swapped
coordinates there fall far outside every territory) and eight in an eastern block (lat 40-46,
lon 40-46; swapped coordinates can stay plausible, and territories on the lat = lon diagonal can
contain their own swapped points). Only ``random.Random.random`` is used, through small helpers, so
a seed gives the same registry on every supported Python version.
"""

from __future__ import annotations

import csv
import json
import math
import random
from dataclasses import dataclass
from pathlib import Path

from latlonfix.geometry import point_in_polygon
from latlonfix.hypotheses import by_name
from latlonfix.registry import TRUTH_COLUMNS
from latlonfix.territories import Territory, territories_to_geojson

DEFAULT_SEED = 17
DEFAULT_ASSETS = 20_000
ASSET_TYPES = (("pole", 0.50), ("meter", 0.30), ("cabinet", 0.12), ("hydrant", 0.08))

WEST = "west"
EAST = "east"

# corruption kinds recorded in the ground truth
SWAP = "swap"
DROPPED_LON_SIGN = "dropped_lon_sign"
DECIMAL_SHIFT = "decimal_shift"
NULL_ISLAND = "null_island"
TRUNCATED = "truncated"
CENTROID_CLUSTER = "centroid_cluster"
REPAIRABLE_KINDS = (SWAP, DROPPED_LON_SIGN, DECIMAL_SHIFT)

SWAP_RATE = 0.015
DROPPED_SIGN_RATE = 0.010
DECIMAL_SHIFT_RATE = 0.005
NULL_ISLAND_RATE = 0.003
TRUNCATED_RATE = 0.008
CLUSTER_COUNT = 3
CLUSTER_SIZE = 40


@dataclass(frozen=True, slots=True)
class AssetRow:
    asset_id: str
    asset_type: str
    territory_id: str
    lat_text: str
    lon_text: str


@dataclass(frozen=True, slots=True)
class TruthEntry:
    asset_id: str
    corruption: str
    block: str
    hypothesis: str
    lat: float | None
    lon: float | None


@dataclass(frozen=True, slots=True)
class SyntheticRegistry:
    seed: int
    territories: tuple[Territory, ...]
    assets: tuple[AssetRow, ...]
    truth: tuple[TruthEntry, ...]


def _below(rng: random.Random, n: int) -> int:
    return min(n - 1, int(rng.random() * n))


def _shuffle(rng: random.Random, items: list) -> None:
    for i in range(len(items) - 1, 0, -1):
        j = _below(rng, i + 1)
        items[i], items[j] = items[j], items[i]


def _star(rng: random.Random, cx: float, cy: float, radius: float) -> list[tuple[float, float]]:
    n = 8 + _below(rng, 9)  # 8..16 vertices
    step = 2 * math.pi / n
    start = rng.random() * step
    ring = []
    for k in range(n):
        angle = start + k * step + (rng.random() - 0.5) * 0.6 * step
        r = radius * (0.55 + 0.45 * rng.random())
        ring.append((round(cx + r * math.cos(angle), 6), round(cy + r * math.sin(angle), 6)))
    return ring


def make_territories(seed: int = DEFAULT_SEED) -> list[Territory]:
    """24 non-overlapping star-shaped territories: 16 west, 8 east."""
    rng = random.Random(seed)
    cells: list[tuple[str, float, float, float]] = []
    for row in range(4):
        for col in range(4):
            cells.append((WEST, -90 + 2.5 * (col + 0.5), 30 + 2.5 * (row + 0.5), 1.1))
    for row in range(3):
        for col in range(3):
            if (row, col) == (0, 2):
                continue
            cells.append((EAST, 40 + 2.0 * (col + 0.5), 40 + 2.0 * (row + 0.5), 0.9))
    out = []
    for i, (block, lon, lat, radius) in enumerate(cells, start=1):
        tid = f"T{i:02d}"
        out.append(
            Territory.create(tid, f"Service area {tid}", block, _star(rng, lon, lat, radius))
        )
    return out


def _sample_inside(rng: random.Random, t: Territory) -> tuple[float, float]:
    x0, y0, x1, y1 = t.bbox
    while True:
        lon = round(x0 + rng.random() * (x1 - x0), 6)
        lat = round(y0 + rng.random() * (y1 - y0), 6)
        if point_in_polygon(lon, lat, t.ring):
            return lat, lon


def _pick_type(rng: random.Random) -> str:
    u = rng.random()
    acc = 0.0
    for name, weight in ASSET_TYPES:
        acc += weight
        if u < acc:
            return name
    return ASSET_TYPES[-1][0]


def _fmt(value: float, places: int = 6) -> str:
    return f"{value:.{places}f}"


def generate_registry(
    seed: int = DEFAULT_SEED, n_assets: int = DEFAULT_ASSETS
) -> SyntheticRegistry:
    if n_assets < 1000:
        raise ValueError("n_assets must be at least 1000")
    rng = random.Random(seed)
    territories = make_territories(seed)
    by_id = {t.id: t for t in territories}

    types: list[str] = []
    tids: list[str] = []
    coords: list[tuple[float, float]] = []
    for _ in range(n_assets):
        t = territories[_below(rng, len(territories))]
        types.append(_pick_type(rng))
        tids.append(t.id)
        coords.append(_sample_inside(rng, t))

    lat_text = [_fmt(lat) for lat, _ in coords]
    lon_text = [_fmt(lon) for _, lon in coords]
    truth: dict[int, TruthEntry] = {}
    pool = list(range(n_assets))
    _shuffle(rng, pool)

    def aid(i: int) -> str:
        return f"A{i + 1:06d}"

    def block_of(i: int) -> str:
        return by_id[tids[i]].block

    def record(i: int, kind: str, hypothesis: str = "", keep_original: bool = True) -> None:
        lat, lon = coords[i]
        truth[i] = TruthEntry(
            aid(i),
            kind,
            block_of(i),
            hypothesis,
            lat if keep_original else None,
            lon if keep_original else None,
        )

    def take(count: int, eligible=lambda i: True) -> list[int]:
        chosen: list[int] = []
        rest: list[int] = []
        for i in pool:
            if len(chosen) < count and eligible(i):
                chosen.append(i)
            else:
                rest.append(i)
        if len(chosen) < count:
            raise RuntimeError("not enough eligible assets for the planted corruptions")
        pool[:] = rest
        return chosen

    def planted(rate: float) -> int:
        return round(rate * n_assets)

    # Centroid clusters: the asset is placed at its stated territory's centroid.
    cluster_ids = [t.id for t in territories if t.contains(t.centroid_lat, t.centroid_lon)]
    _shuffle(rng, cluster_ids)
    for tid in cluster_ids[:CLUSTER_COUNT]:
        t = by_id[tid]
        for i in take(CLUSTER_SIZE):
            tids[i] = tid
            coords[i] = (round(t.centroid_lat, 6), round(t.centroid_lon, 6))
            lat_text[i], lon_text[i] = _fmt(coords[i][0]), _fmt(coords[i][1])
            record(i, CENTROID_CLUSTER, keep_original=False)

    swap = by_name("swap")
    for i in take(planted(SWAP_RATE)):
        lat, lon = swap.invert(*coords[i])
        lat_text[i], lon_text[i] = _fmt(lat), _fmt(lon)
        record(i, SWAP, "swap")

    negate_lon = by_name("negate_lon")
    for i in take(planted(DROPPED_SIGN_RATE), lambda i: block_of(i) == WEST):
        lat, lon = negate_lon.invert(*coords[i])
        lat_text[i], lon_text[i] = _fmt(lat), _fmt(lon)
        record(i, DROPPED_LON_SIGN, "negate_lon")

    lat_x10 = by_name("lat_x10")
    lon_x10 = by_name("lon_x10")
    for i in take(planted(DECIMAL_SHIFT_RATE)):
        h = lat_x10 if rng.random() < 0.5 else lon_x10
        lat, lon = h.invert(*coords[i])
        # one more decimal place than the original, so the shift loses no information
        lat_text[i], lon_text[i] = (
            _fmt(lat, 7 if h is lat_x10 else 6),
            _fmt(lon, 7 if h is lon_x10 else 6),
        )
        record(i, DECIMAL_SHIFT, h.name)

    for i in take(planted(NULL_ISLAND_RATE)):
        lat_text[i] = lon_text[i] = _fmt(0.0)
        record(i, NULL_ISLAND)

    # Truncation must keep the point inside its territory, so the corruption never doubles as a
    # territory violation.
    def survives_rounding(i: int) -> bool:
        lat, lon = coords[i]
        return by_id[tids[i]].contains(round(lat, 2), round(lon, 2))

    for i in take(planted(TRUNCATED_RATE), survives_rounding):
        lat_text[i], lon_text[i] = _fmt(coords[i][0], 2), _fmt(coords[i][1], 2)
        record(i, TRUNCATED)

    assets = tuple(
        AssetRow(aid(i), types[i], tids[i], lat_text[i], lon_text[i]) for i in range(n_assets)
    )
    truth_rows = tuple(truth[i] for i in sorted(truth))
    return SyntheticRegistry(seed, tuple(territories), assets, truth_rows)


def write_registry(reg: SyntheticRegistry, out_dir: str | Path) -> dict[str, Path]:
    """Write assets.csv, territories.geojson and ground_truth.csv; return their paths."""

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths = {
        "assets": out / "assets.csv",
        "territories": out / "territories.geojson",
        "truth": out / "ground_truth.csv",
    }
    with paths["assets"].open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["asset_id", "asset_type", "territory_id", "latitude", "longitude"])
        for a in reg.assets:
            w.writerow([a.asset_id, a.asset_type, a.territory_id, a.lat_text, a.lon_text])
    paths["territories"].write_text(
        json.dumps(territories_to_geojson(reg.territories), indent=1) + "\n", encoding="utf-8"
    )
    with paths["truth"].open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(TRUTH_COLUMNS)
        for t in reg.truth:
            w.writerow(
                [
                    t.asset_id,
                    t.corruption,
                    t.block,
                    t.hypothesis,
                    "" if t.lat is None else _fmt(t.lat),
                    "" if t.lon is None else _fmt(t.lon),
                ]
            )
    return paths
