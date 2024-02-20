"""Repair proposals: a coordinate is repaired only when exactly one hypothesis fits."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from latlonfix.checks import is_out_of_range, is_outside_territory
from latlonfix.geometry import haversine_km
from latlonfix.hypotheses import HYPOTHESES
from latlonfix.registry import Asset
from latlonfix.territories import TerritoryIndex

PROPOSED = "proposed"
AMBIGUOUS = "ambiguous"
UNRESOLVED = "unresolved"


@dataclass(frozen=True, slots=True)
class Candidate:
    hypothesis: str
    lat: float
    lon: float


@dataclass(frozen=True, slots=True)
class Repair:
    asset_id: str
    territory_id: str
    status: str
    observed_lat: float
    observed_lon: float
    candidates: tuple[Candidate, ...]  # every hypothesis that lands inside, in name order

    @property
    def chosen(self) -> Candidate | None:
        return self.candidates[0] if self.status == PROPOSED else None

    @property
    def displacement_km(self) -> float | None:
        """Kilometres the repair moves the asset; None without a repair or a valid origin."""
        chosen = self.chosen
        if chosen is None or is_out_of_range(self.observed_lat, self.observed_lon):
            return None
        return haversine_km(self.observed_lat, self.observed_lon, chosen.lat, chosen.lon)


def needs_repair(asset: Asset, index: TerritoryIndex) -> bool:
    """Only assets that are out of range or outside their stated territory are candidates."""
    return is_out_of_range(asset.lat, asset.lon) or is_outside_territory(asset, index)


def propose(asset: Asset, index: TerritoryIndex) -> Repair:
    """Apply every hypothesis; the stated territory is the only judge.

    Exactly one distinct point inside the territory gives ``proposed``; several distinct points give
    ``ambiguous`` and none gives ``unresolved``. Hypotheses that land on the same point (for example
    ``negate_lat`` and ``swap_negate_lon`` on (-30, 30) when the territory is symmetric) are one
    repair, not a conflict: the first in name order is kept.
    """
    hits: list[Candidate] = []
    if asset.territory_id in index:
        for h in HYPOTHESES:
            lat, lon = h.apply(asset.lat, asset.lon)
            if is_out_of_range(lat, lon) or not index.contains(asset.territory_id, lat, lon):
                continue
            if all((c.lat, c.lon) != (lat, lon) for c in hits):
                hits.append(Candidate(h.name, lat, lon))
    if len(hits) == 1:
        status = PROPOSED
    elif hits:
        status = AMBIGUOUS
    else:
        status = UNRESOLVED
    return Repair(asset.asset_id, asset.territory_id, status, asset.lat, asset.lon, tuple(hits))


def repair_registry(assets: Iterable[Asset], index: TerritoryIndex) -> list[Repair]:
    """One Repair per asset that needs one, in input order."""
    return [propose(a, index) for a in assets if needs_repair(a, index)]
