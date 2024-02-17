"""Per-asset geocode checks."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from latlonfix.registry import Asset, decimal_places
from latlonfix.territories import TerritoryIndex

NULL_ISLAND = "null_island"
OUT_OF_RANGE = "out_of_range"
OUTSIDE_TERRITORY = "outside_territory"
LOW_PRECISION = "low_precision"
CENTROID_GEOCODE = "centroid_geocode"
SHARED_COORDINATES = "shared_coordinates"

CHECK_NAMES = (
    NULL_ISLAND,
    OUT_OF_RANGE,
    OUTSIDE_TERRITORY,
    LOW_PRECISION,
    CENTROID_GEOCODE,
    SHARED_COORDINATES,
)

LOW_PRECISION_MAX_PLACES = 2
CENTROID_MIN_ASSETS = 5
CENTROID_TOLERANCE_DEG = 1e-6
# float noise allowance on the centroid tolerance (coordinates are 6-decimal text)
_TOLERANCE_SLACK = 1e-9


@dataclass(frozen=True, slots=True)
class Finding:
    asset_id: str
    check: str
    detail: str


def is_null_island(lat: float, lon: float) -> bool:
    return lat == 0 and lon == 0


def is_out_of_range(lat: float, lon: float) -> bool:
    return not (-90 <= lat <= 90 and -180 <= lon <= 180)


def is_outside_territory(asset: Asset, index: TerritoryIndex) -> bool:
    """Outside the stated territory (an unknown territory id counts as outside)."""
    return not index.contains(asset.territory_id, asset.lat, asset.lon)


def _coordinate_groups(assets: Iterable[Asset]) -> dict[tuple[float, float], list[Asset]]:
    groups: dict[tuple[float, float], list[Asset]] = defaultdict(list)
    for a in assets:
        groups[(a.lat, a.lon)].append(a)
    return groups


def run_checks(assets: Sequence[Asset], index: TerritoryIndex) -> list[Finding]:
    """Run every check; findings are sorted by (check order, asset id)."""
    findings: list[Finding] = []
    for a in assets:
        if is_null_island(a.lat, a.lon):
            findings.append(Finding(a.asset_id, NULL_ISLAND, "coordinates are exactly (0, 0)"))
        if is_out_of_range(a.lat, a.lon):
            findings.append(
                Finding(
                    a.asset_id,
                    OUT_OF_RANGE,
                    f"({a.lat_text}, {a.lon_text}) is not a valid position",
                )
            )
        if a.territory_id not in index:
            findings.append(
                Finding(
                    a.asset_id,
                    OUTSIDE_TERRITORY,
                    f"territory {a.territory_id} is not in the registry",
                )
            )
        elif is_outside_territory(a, index):
            findings.append(
                Finding(
                    a.asset_id,
                    OUTSIDE_TERRITORY,
                    f"({a.lat_text}, {a.lon_text}) is outside {a.territory_id}",
                )
            )
        places = max(decimal_places(a.lat_text), decimal_places(a.lon_text))
        if places <= LOW_PRECISION_MAX_PLACES:
            findings.append(
                Finding(
                    a.asset_id, LOW_PRECISION, f"coordinates written with {places} decimal places"
                )
            )

    centroids = [t.centroid for t in index.territories()]
    groups = _coordinate_groups(assets)
    for (lat, lon), members in groups.items():
        if len(members) >= CENTROID_MIN_ASSETS and any(
            abs(lon - cx) <= CENTROID_TOLERANCE_DEG + _TOLERANCE_SLACK
            and abs(lat - cy) <= CENTROID_TOLERANCE_DEG + _TOLERANCE_SLACK
            for cx, cy in centroids
        ):
            for m in members:
                findings.append(
                    Finding(
                        m.asset_id,
                        CENTROID_GEOCODE,
                        f"{len(members)} assets share ({m.lat_text}, {m.lon_text}),"
                        " a territory centroid",
                    )
                )
        if len(members) >= 2 and not is_null_island(lat, lon):
            kinds = sorted({m.asset_type for m in members})
            if len(kinds) >= 2:
                for m in members:
                    findings.append(
                        Finding(
                            m.asset_id,
                            SHARED_COORDINATES,
                            f"shared by {len(members)} assets of types {', '.join(kinds)}",
                        )
                    )

    order = {name: i for i, name in enumerate(CHECK_NAMES)}
    findings.sort(key=lambda f: (order[f.check], f.asset_id))
    return findings


def flagged_ids(findings: Iterable[Finding], check: str) -> set[str]:
    return {f.asset_id for f in findings if f.check == check}
