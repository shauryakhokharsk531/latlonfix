"""Reading and writing the asset registry CSV.

Rows are kept as raw text so that rows without a repair can be written back byte for byte.
Coordinates keep their original text: decimal places are counted from the text, not the float.
"""

from __future__ import annotations

import csv
import io
import math
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path

REQUIRED_COLUMNS = ("asset_id", "asset_type", "territory_id", "latitude", "longitude")
AUDIT_COLUMNS = ("original_latitude", "original_longitude", "repair_hypothesis")
TRUTH_COLUMNS = (
    "asset_id",
    "corruption",
    "block",
    "hypothesis",
    "original_latitude",
    "original_longitude",
)


@dataclass(frozen=True, slots=True)
class Asset:
    asset_id: str
    asset_type: str
    territory_id: str
    lat_text: str
    lon_text: str
    lat: float
    lon: float
    line_no: int
    raw: str  # the CSV line exactly as read, including its line terminator


@dataclass(frozen=True, slots=True)
class AssetFile:
    header_raw: str
    columns: tuple[str, ...]
    assets: tuple[Asset, ...]


@dataclass(frozen=True, slots=True)
class TruthRow:
    asset_id: str
    corruption: str
    block: str
    hypothesis: str
    lat: float | None
    lon: float | None


def decimal_places(text: str) -> int:
    """Number of digits after the decimal point in the text: "35.120000" is 6, "35.12" is 2."""
    try:
        exponent = Decimal(text.strip()).as_tuple().exponent
    except InvalidOperation:
        raise ValueError(f"not a decimal number: {text!r}") from None
    if not isinstance(exponent, int):
        raise ValueError(f"not a finite number: {text!r}")
    return max(0, -exponent)


def parse_coordinate(text: str) -> float:
    value = float(text)
    if not math.isfinite(value):
        raise ValueError(f"coordinate must be finite: {text!r}")
    return value


def _lines(text: str) -> list[tuple[int, str]]:
    """Split into CSV records as (first physical line number, raw text with its terminator).

    A quoted field may contain a line break, so physical lines are joined until the quotes balance.
    """
    records: list[tuple[int, str]] = []
    pending = ""
    start = 1
    for number, physical in enumerate(io.StringIO(text, newline=""), start=1):
        if not pending:
            start = number
        pending += physical
        if pending.count('"') % 2 == 0:
            records.append((start, pending))
            pending = ""
    if pending:
        records.append((start, pending))
    return records


def _fields(line: str) -> list[str]:
    rows = list(csv.reader([line]))
    return rows[0] if rows else []


def read_assets(path: str | Path) -> AssetFile:
    text = Path(path).read_bytes().decode("utf-8")
    lines = _lines(text)
    if not lines:
        raise ValueError("empty registry file")
    header = _fields(lines[0][1])
    missing = [c for c in REQUIRED_COLUMNS if c not in header]
    if missing:
        raise ValueError(f"registry is missing columns: {', '.join(missing)}")
    idx = {name: header.index(name) for name in REQUIRED_COLUMNS}
    needed = max(idx.values()) + 1  # repaired files carry short rows without audit values
    assets: list[Asset] = []
    for offset, line in lines[1:]:
        if not line.strip():
            continue
        row = _fields(line)
        if len(row) < needed:
            raise ValueError(f"line {offset}: expected at least {needed} fields, got {len(row)}")
        lat_text = row[idx["latitude"]].strip()
        lon_text = row[idx["longitude"]].strip()
        try:
            lat = parse_coordinate(lat_text)
            lon = parse_coordinate(lon_text)
        except ValueError as exc:
            raise ValueError(f"line {offset}: {exc}") from None
        assets.append(
            Asset(
                asset_id=row[idx["asset_id"]],
                asset_type=row[idx["asset_type"]],
                territory_id=row[idx["territory_id"]],
                lat_text=lat_text,
                lon_text=lon_text,
                lat=lat,
                lon=lon,
                line_no=offset,
                raw=line,
            )
        )
    return AssetFile(lines[0][1], tuple(header), tuple(assets))


def read_truth(path: str | Path) -> dict[str, TruthRow]:
    out: dict[str, TruthRow] = {}
    with Path(path).open(newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            lat = row["original_latitude"]
            lon = row["original_longitude"]
            out[row["asset_id"]] = TruthRow(
                asset_id=row["asset_id"],
                corruption=row["corruption"],
                block=row["block"],
                hypothesis=row["hypothesis"],
                lat=float(lat) if lat else None,
                lon=float(lon) if lon else None,
            )
    return out


def _terminator(line: str) -> str:
    if line.endswith("\r\n"):
        return "\r\n"
    if line.endswith(("\n", "\r")):
        return line[-1]
    return ""


def _format_row(fields: list[str], terminator: str) -> str:
    buf = io.StringIO()
    csv.writer(buf, lineterminator="").writerow(fields)
    return buf.getvalue() + terminator


def format_coordinate(value: float) -> str:
    text = f"{value:.6f}"
    return "0.000000" if text == "-0.000000" else text


def write_repaired(
    source: AssetFile,
    repairs: dict[str, tuple[str, float, float]],
    path: str | Path,
) -> int:
    """Write the registry with repairs applied; return the number of rewritten rows.

    ``repairs`` maps asset_id to (hypothesis name, new latitude, new longitude). The header gains
    the audit columns; a repaired row gets the original coordinates and the hypothesis appended.
    Blank lines are dropped. Every other row is copied through untouched, so it is
    byte-identical to the input (and, like any short CSV row, has no values for the audit
    columns).
    """
    clash = [c for c in AUDIT_COLUMNS if c in source.columns]
    if clash:
        raise ValueError(f"registry already has audit columns: {', '.join(clash)}")
    lat_i = source.columns.index("latitude")
    lon_i = source.columns.index("longitude")
    header_end = _terminator(source.header_raw)
    out = [source.header_raw.rstrip("\r\n") + "," + ",".join(AUDIT_COLUMNS) + header_end]
    changed = 0
    for asset in source.assets:
        fix = repairs.get(asset.asset_id)
        if fix is None:
            out.append(asset.raw)
            continue
        hypothesis, lat, lon = fix
        fields = _fields(asset.raw)
        original = (fields[lat_i], fields[lon_i])
        fields[lat_i] = format_coordinate(lat)
        fields[lon_i] = format_coordinate(lon)
        fields.extend([original[0], original[1], hypothesis])
        out.append(_format_row(fields, _terminator(asset.raw)))
        changed += 1
    Path(path).write_text("".join(out), encoding="utf-8", newline="")
    return changed
