"""Repair hypotheses as invertible transforms on (latitude, longitude).

``apply`` is the repair: it maps an observed (wrong) coordinate to a candidate original. ``invert``
is the corruption that ``apply`` undoes; the data generator plants corruptions with it, and the
tests check ``invert(apply(p)) == p``.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

Coord = tuple[float, float]
Transform = Callable[[float, float], Coord]


@dataclass(frozen=True, slots=True)
class Hypothesis:
    name: str
    description: str
    _forward: Transform
    _inverse: Transform

    def apply(self, lat: float, lon: float) -> Coord:
        return self._forward(lat, lon)

    def invert(self, lat: float, lon: float) -> Coord:
        return self._inverse(lat, lon)


def _swap(lat: float, lon: float) -> Coord:
    return lon, lat


def _negate_lon(lat: float, lon: float) -> Coord:
    return lat, -lon


def _negate_lat(lat: float, lon: float) -> Coord:
    return -lat, lon


def _negate_both(lat: float, lon: float) -> Coord:
    return -lat, -lon


def _swap_negate_lon(lat: float, lon: float) -> Coord:
    # swap gives (lon, lat); negating the new longitude gives (lon, -lat)
    return lon, -lat


def _unswap_negate_lon(lat: float, lon: float) -> Coord:
    return -lon, lat


def _lat_x10(lat: float, lon: float) -> Coord:
    return lat * 10, lon


def _lat_div10(lat: float, lon: float) -> Coord:
    return lat / 10, lon


def _lon_x10(lat: float, lon: float) -> Coord:
    return lat, lon * 10


def _lon_div10(lat: float, lon: float) -> Coord:
    return lat, lon / 10


# Sorted by name: candidates are always listed in this order.
HYPOTHESES: tuple[Hypothesis, ...] = (
    Hypothesis("lat_div10", "latitude read ten times too large", _lat_div10, _lat_x10),
    Hypothesis("lat_x10", "latitude lost a decimal place", _lat_x10, _lat_div10),
    Hypothesis("lon_div10", "longitude read ten times too large", _lon_div10, _lon_x10),
    Hypothesis("lon_x10", "longitude lost a decimal place", _lon_x10, _lon_div10),
    Hypothesis("negate_both", "both signs dropped", _negate_both, _negate_both),
    Hypothesis("negate_lat", "latitude sign dropped", _negate_lat, _negate_lat),
    Hypothesis("negate_lon", "longitude sign dropped", _negate_lon, _negate_lon),
    Hypothesis("swap", "latitude and longitude swapped", _swap, _swap),
    Hypothesis(
        "swap_negate_lon",
        "swapped, and the new longitude sign dropped",
        _swap_negate_lon,
        _unswap_negate_lon,
    ),
)

_BY_NAME = {h.name: h for h in HYPOTHESES}


def by_name(name: str) -> Hypothesis:
    try:
        return _BY_NAME[name]
    except KeyError:
        raise KeyError(f"unknown hypothesis {name!r}") from None
