from __future__ import annotations

from pathlib import Path

import pytest

from latlonfix.registry import (
    AUDIT_COLUMNS,
    decimal_places,
    format_coordinate,
    read_assets,
    write_repaired,
)


@pytest.mark.parametrize(
    ("text", "places"),
    [
        ("35.120000", 6),
        ("35.12", 2),
        ("35", 0),
        ("-88.5", 1),
        ("0.000000", 6),
        ("3.5123456", 7),
        (" 41.30 ", 2),
    ],
)
def test_decimal_places_counted_from_text(text, places):
    assert decimal_places(text) == places


def test_decimal_places_rejects_garbage():
    with pytest.raises(ValueError, match="not a"):
        decimal_places("abc")
    with pytest.raises(ValueError, match="finite"):
        decimal_places("NaN")


def test_format_coordinate_has_six_places_and_no_negative_zero():
    assert format_coordinate(35.12) == "35.120000"
    assert format_coordinate(-0.0000001) == "0.000000"
    assert format_coordinate(-88.1234564) == "-88.123456"


def _write(path: Path, text: str) -> Path:
    path.write_bytes(text.encode("utf-8"))
    return path


def test_read_assets_keeps_text_and_raw_lines(tmp_path):
    src = _write(
        tmp_path / "a.csv",
        "asset_id,asset_type,territory_id,latitude,longitude\r\n"
        "A1,pole,T01,35.120000,-88.5\r\n"
        "\r\n"
        "A2,meter,T02,35.12,-88.000001\r\n",
    )
    f = read_assets(src)
    assert [a.asset_id for a in f.assets] == ["A1", "A2"]
    assert f.assets[0].lat_text == "35.120000" and f.assets[0].lon == -88.5
    assert f.assets[0].raw == "A1,pole,T01,35.120000,-88.5\r\n"
    assert f.assets[1].line_no == 4


def test_read_assets_accepts_reordered_columns(tmp_path):
    src = _write(
        tmp_path / "a.csv",
        "longitude,latitude,asset_id,territory_id,asset_type,note\n-88.5,35.5,A1,T01,pole,x\n",
    )
    (a,) = read_assets(src).assets
    assert (a.lat, a.lon, a.asset_id) == (35.5, -88.5, "A1")


@pytest.mark.parametrize(
    ("body", "message"),
    [
        ("", "empty"),
        ("asset_id,latitude\nA1,1\n", "missing columns"),
        (
            "asset_id,asset_type,territory_id,latitude,longitude\nA1,pole,T01,abc,2\n",
            "line 2",
        ),
        ("asset_id,asset_type,territory_id,latitude,longitude\nA1,pole,T01,nan,2\n", "finite"),
        (
            "asset_id,asset_type,territory_id,latitude,longitude\nA1,pole,T01\n",
            "expected at least 5",
        ),
    ],
)
def test_read_assets_rejects_bad_files(tmp_path, body, message):
    with pytest.raises(ValueError, match=message):
        read_assets(_write(tmp_path / "a.csv", body))


def test_write_repaired_only_touches_repaired_rows(tmp_path):
    text = (
        "asset_id,asset_type,territory_id,latitude,longitude\r\n"
        "A1,pole,T01,35.120000,-88.500000\r\n"
        'A2,"me,ter",T01,-88.500000,35.120000\r\n'
        "A3,pole,T01,35.12,-88.5"
    )
    src = _write(tmp_path / "a.csv", text)
    source = read_assets(src)
    out = tmp_path / "fixed.csv"
    n = write_repaired(source, {"A2": ("swap", 35.12, -88.5)}, out)
    assert n == 1
    lines = out.read_bytes().decode("utf-8").split("\r\n")
    assert lines[0] == (
        "asset_id,asset_type,territory_id,latitude,longitude," + ",".join(AUDIT_COLUMNS)
    )
    assert lines[1] == "A1,pole,T01,35.120000,-88.500000"
    assert lines[2] == 'A2,"me,ter",T01,35.120000,-88.500000,-88.500000,35.120000,swap'
    assert lines[3] == "A3,pole,T01,35.12,-88.5"


def test_write_repaired_refuses_existing_audit_columns(tmp_path):
    src = _write(
        tmp_path / "a.csv",
        "asset_id,asset_type,territory_id,latitude,longitude,original_latitude\nA1,pole,T,1,2,3\n",
    )
    with pytest.raises(ValueError, match="audit columns"):
        write_repaired(read_assets(src), {}, tmp_path / "o.csv")


def test_quoted_field_with_a_line_break_is_one_record(tmp_path):
    text = (
        "asset_id,asset_type,territory_id,latitude,longitude,notes\n"
        'A1,pole,T01,35.12,-88.5,"two\nlines"\n'
        'A2,pole,T01,-88.5,35.12,"x ""q"" y"\n'
    )
    source = read_assets(_write(tmp_path / "n.csv", text))
    assert [a.asset_id for a in source.assets] == ["A1", "A2"]
    assert source.assets[0].raw == 'A1,pole,T01,35.12,-88.5,"two\nlines"\n'
    assert [a.line_no for a in source.assets] == [2, 4]
    out = tmp_path / "fixed.csv"
    write_repaired(source, {"A2": ("swap", 35.12, -88.5)}, out)
    written = out.read_text(encoding="utf-8")
    assert 'A1,pole,T01,35.12,-88.5,"two\nlines"\n' in written
