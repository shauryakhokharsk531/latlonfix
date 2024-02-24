from __future__ import annotations

import csv
import io

import pytest
from conftest import normalise

from latlonfix.cli import main
from latlonfix.registry import AUDIT_COLUMNS


def run(capsys, *argv):
    code = main([str(a) for a in argv])
    captured = capsys.readouterr()
    return code, normalise(captured.out), normalise(captured.err)


def test_generate_writes_three_files(tmp_path, capsys):
    code, out, _ = run(capsys, "generate", "--seed", "17", "--assets", 1500, "--out", tmp_path)
    assert code == 0
    assert "seed 17: 24 territories, 1500 assets" in out and "synthetic" in out
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "assets.csv",
        "ground_truth.csv",
        "territories.geojson",
    ]


def test_check_reports_counts(seed17, capsys):
    code, out, _ = run(
        capsys,
        "check",
        seed17.directory / "assets.csv",
        "--territories",
        seed17.directory / "territories.geojson",
    )
    assert code == 0
    assert "20000 assets, 24 territories" in out
    assert "null_island 60" in out and "out_of_range 0" in out and "low_precision 160" in out


def test_check_list_prints_findings(seed17, capsys):
    code, out, _ = run(capsys, "check", seed17.directory / "assets.csv", "--list")
    assert code == 0
    assert "null_island" in out and "is outside T" in out


def test_repair_dry_run_writes_nothing(seed17, tmp_path, capsys):
    code, out, _ = run(capsys, "repair", seed17.directory / "assets.csv")
    assert code == 0
    assert "proposed 576" in out and "swap 276" in out and "negate_lon 200" in out
    assert "unresolved 60" in out and "ambiguous 0" in out


def test_repair_apply_requires_out(seed17, capsys):
    code, _, err = run(capsys, "repair", seed17.directory / "assets.csv", "--apply")
    assert code == 2 and "--apply needs --out" in err


def test_repair_apply_writes_audit_columns_and_leaves_other_rows_byte_identical(
    seed17, tmp_path, capsys
):
    out_path = tmp_path / "fixed.csv"
    code, out, _ = run(
        capsys, "repair", seed17.directory / "assets.csv", "--apply", "--out", out_path
    )
    assert code == 0 and "576 rows repaired" in out
    src_lines = (seed17.directory / "assets.csv").read_bytes().decode().split("\n")
    out_lines = out_path.read_bytes().decode().split("\n")
    assert len(src_lines) == len(out_lines)
    assert out_lines[0] == src_lines[0] + "," + ",".join(AUDIT_COLUMNS)
    proposed = {r.asset_id for r in seed17.repairs if r.status == "proposed"}
    changed = 0
    for before, after in zip(src_lines[1:], out_lines[1:], strict=True):
        asset_id = before.split(",")[0]
        if asset_id in proposed:
            changed += 1
            fields = next(csv.reader(io.StringIO(after)))
            assert len(fields) == 8
            original = next(csv.reader(io.StringIO(before)))
            assert fields[5:7] == original[3:5]
            assert fields[7] in {"swap", "negate_lon", "lat_x10", "lon_x10"}
        else:
            assert after == before
    assert changed == 576


def test_repaired_file_passes_the_territory_check(seed17, tmp_path, capsys):
    fixed = tmp_path / "fixed.csv"
    run(capsys, "repair", seed17.directory / "assets.csv", "--apply", "--out", fixed)
    _, out, _ = run(capsys, "check", fixed)
    # 636 outside before; the 60 null-island rows remain
    assert "outside_territory 60" in out


def test_summary_with_truth_reports_evaluation_and_examples(seed17, capsys):
    code, out, _ = run(
        capsys,
        "summary",
        seed17.directory / "assets.csv",
        "--truth",
        seed17.directory / "ground_truth.csv",
    )
    assert code == 0
    assert "wrong repairs 0 of 576 proposed" in out
    assert "undetectable corruptions 24" in out
    assert "swap_west 1.000" in out and "dropped_lon_sign 1.000" in out
    assert "centroid_geocode precision 1.000" in out
    assert out.count(" -> (") == 3


def test_summary_without_truth_skips_evaluation(seed17, capsys):
    code, out, _ = run(capsys, "summary", seed17.directory / "assets.csv")
    assert code == 0 and "Evaluation" not in out and "Example repairs" in out


def test_missing_file_is_a_clean_error(tmp_path, capsys):
    code, _, err = run(capsys, "check", tmp_path / "nope.csv")
    assert code == 1 and err.startswith("latlonfix:")


def test_unknown_command_exits_with_usage_error():
    with pytest.raises(SystemExit) as exc:
        main(["frobnicate"])
    assert exc.value.code == 2
