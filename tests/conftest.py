from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import pytest

from latlonfix.checks import Finding, run_checks
from latlonfix.generate import SyntheticRegistry, generate_registry, write_registry
from latlonfix.registry import Asset, AssetFile, TruthRow, read_assets, read_truth
from latlonfix.repair import Repair, repair_registry
from latlonfix.territories import Territory, TerritoryIndex

ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


def normalise(text: str) -> str:
    """Strip ANSI codes and collapse whitespace before asserting on CLI output."""
    return " ".join(ANSI.sub("", text).split())


def make_asset(
    asset_id: str, tid: str, lat_text: str, lon_text: str, asset_type: str = "pole"
) -> Asset:
    return Asset(
        asset_id=asset_id,
        asset_type=asset_type,
        territory_id=tid,
        lat_text=lat_text,
        lon_text=lon_text,
        lat=float(lat_text),
        lon=float(lon_text),
        line_no=0,
        raw="",
    )


@pytest.fixture(scope="session")
def square_index() -> TerritoryIndex:
    """One 10-degree square territory, lat 25..35 and lon 25..35."""
    ring = [(25.0, 25.0), (35.0, 25.0), (35.0, 35.0), (25.0, 35.0)]
    return TerritoryIndex([Territory.create("SQ", "Square", "west", ring)])


@pytest.fixture(scope="session")
def rect_index() -> TerritoryIndex:
    """A non-symmetric territory: lat 25..35, lon 25..30."""
    ring = [(25.0, 25.0), (30.0, 25.0), (30.0, 35.0), (25.0, 35.0)]
    return TerritoryIndex([Territory.create("RC", "Rectangle", "east", ring)])


@dataclass(frozen=True)
class Seed17:
    registry: SyntheticRegistry
    directory: Path
    source: AssetFile
    truth: dict[str, TruthRow]
    index: TerritoryIndex
    findings: list[Finding]
    repairs: list[Repair]


@pytest.fixture(scope="session")
def seed17(tmp_path_factory: pytest.TempPathFactory) -> Seed17:
    reg = generate_registry(17)
    directory = tmp_path_factory.mktemp("seed17")
    paths = write_registry(reg, directory)
    source = read_assets(paths["assets"])
    index = TerritoryIndex(reg.territories)
    return Seed17(
        registry=reg,
        directory=directory,
        source=source,
        truth=read_truth(paths["truth"]),
        index=index,
        findings=run_checks(source.assets, index),
        repairs=repair_registry(source.assets, index),
    )
