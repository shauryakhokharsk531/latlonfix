"""Command line interface: generate, check, repair, summary."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from latlonfix.checks import Finding, run_checks
from latlonfix.evaluate import evaluate
from latlonfix.generate import DEFAULT_ASSETS, DEFAULT_SEED, generate_registry, write_registry
from latlonfix.registry import AssetFile, read_assets, read_truth, write_repaired
from latlonfix.repair import PROPOSED, Repair, repair_registry
from latlonfix.report import (
    format_check_counts,
    format_evaluation,
    format_examples,
    format_repair_counts,
)
from latlonfix.territories import TerritoryIndex, load_territories


def _out(lines: Sequence[str]) -> None:
    print("\n".join(lines))


def _load(args: argparse.Namespace) -> tuple[AssetFile, TerritoryIndex]:
    return read_assets(args.assets), TerritoryIndex(load_territories(args.territories))


def cmd_generate(args: argparse.Namespace) -> int:
    reg = generate_registry(args.seed, args.assets)
    paths = write_registry(reg, args.out)
    _out(
        [
            f"seed {reg.seed}: {len(reg.territories)} territories, {len(reg.assets)} assets,"
            f" {len(reg.truth)} planted corruptions (synthetic data)",
            *(f"wrote {path}" for path in paths.values()),
        ]
    )
    return 0


def _finding_line(f: Finding) -> str:
    return f"{f.check}\t{f.asset_id}\t{f.detail}"


def cmd_check(args: argparse.Namespace) -> int:
    source, index = _load(args)
    findings = run_checks(source.assets, index)
    _out([f"{len(source.assets)} assets, {len(index)} territories", *format_check_counts(findings)])
    if args.list:
        _out([_finding_line(f) for f in findings])
    return 0


def _repair_line(r: Repair) -> str:
    if r.status == PROPOSED:
        c = r.chosen
        assert c is not None
        return (
            f"{r.asset_id}\tproposed\t{c.hypothesis}\t"
            f"({r.observed_lat}, {r.observed_lon}) -> ({c.lat:.6f}, {c.lon:.6f})"
        )
    names = ",".join(c.hypothesis for c in r.candidates)
    return f"{r.asset_id}\t{r.status}\t{names}\t({r.observed_lat}, {r.observed_lon})"


def cmd_repair(args: argparse.Namespace) -> int:
    if args.apply and not args.out:
        print("latlonfix repair: --apply needs --out", file=sys.stderr)
        return 2
    source, index = _load(args)
    repairs = repair_registry(source.assets, index)
    _out(format_repair_counts(repairs))
    if args.list:
        _out([_repair_line(r) for r in repairs])
    if args.apply:
        fixes = {
            r.asset_id: (r.chosen.hypothesis, r.chosen.lat, r.chosen.lon)
            for r in repairs
            if r.chosen is not None
        }
        n = write_repaired(source, fixes, args.out)
        print(f"wrote {args.out}: {n} rows repaired, original coordinates kept in audit columns")
    return 0


def cmd_summary(args: argparse.Namespace) -> int:
    source, index = _load(args)
    findings = run_checks(source.assets, index)
    repairs = repair_registry(source.assets, index)
    lines = [
        f"latlonfix summary: {len(source.assets)} assets, {len(index)} territories",
        "",
        *format_check_counts(findings),
        "",
        *format_repair_counts(repairs),
    ]
    if args.truth:
        lines += ["", *format_evaluation(evaluate(read_truth(args.truth), findings, repairs))]
    lines += ["", *format_examples(repairs, index)]
    _out(lines)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="latlonfix", description="Geocode QA with unambiguous coordinate repairs."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    def add_inputs(p: argparse.ArgumentParser) -> None:
        p.add_argument("assets", type=Path, help="asset registry CSV")
        p.add_argument(
            "--territories", type=Path, default=None, help="territory GeoJSON (default: bundled)"
        )

    gen = sub.add_parser("generate", help="write a synthetic registry with planted corruptions")
    gen.add_argument("--seed", type=int, default=DEFAULT_SEED)
    gen.add_argument("--assets", type=int, default=DEFAULT_ASSETS, help="number of assets")
    gen.add_argument("--out", type=Path, default=Path("data"), help="output directory")
    gen.set_defaults(func=cmd_generate)

    chk = sub.add_parser("check", help="run the per-asset checks")
    add_inputs(chk)
    chk.add_argument("--list", action="store_true", help="print every finding")
    chk.set_defaults(func=cmd_check)

    rep = sub.add_parser("repair", help="propose repairs; --apply writes a fixed CSV")
    add_inputs(rep)
    rep.add_argument("--list", action="store_true", help="print every repair decision")
    rep.add_argument("--apply", action="store_true", help="write the repaired registry")
    rep.add_argument("--out", type=Path, help="output CSV for --apply")
    rep.set_defaults(func=cmd_repair)

    summ = sub.add_parser("summary", help="checks, repairs and (with --truth) evaluation")
    add_inputs(summ)
    summ.add_argument("--truth", type=Path, help="ground_truth.csv from `generate`")
    summ.set_defaults(func=cmd_summary)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (OSError, ValueError) as exc:
        print(f"latlonfix: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
