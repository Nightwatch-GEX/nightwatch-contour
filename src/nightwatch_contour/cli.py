"""Text and JSON views of a single snapshot."""

from __future__ import annotations

import argparse
from datetime import date
from importlib.resources import files
import json
from math import isfinite
from pathlib import Path

from .analysis import HeatmapAnalysis, analyze_heatmap
from .client import SnapshotError, get_heatmap_snapshot
from .score import assess_structure


def _label(code: str) -> str:
    return code.replace("_", " ").capitalize()


def _report(result: HeatmapAnalysis, source: str, show_freshness: bool = True) -> str:
    formation = "Range-bound" if result.formation == "range_bound" else _label(result.formation)
    lines = [
        "NIGHTWATCH CONTOUR  /  Dealer GEX Heatmap",
        f"{result.ticker or 'Grid'}    Spot {result.spot:g}    {result.session_date_et} ET",
        f"{source}    Freshness: {result.freshness}" if show_freshness else source,
        "",
        f"Formation          {formation}",
    ]
    if result.also_present:
        lines.append("Also present       " + ", ".join(map(_label, result.also_present)))
    for name, level in (
        ("Dominant wall", result.key_levels.dominant_wall),
        ("Peak positive GEX", result.key_levels.peak_positive_gex),
    ):
        value = f"{level.strike:g}  ({level.net_gex:+,.2f} USD)" if level else "Unavailable"
        lines.append(f"{name:<19}{value}")
    if result.skipped_cells:
        lines.append(f"Skipped cells      {result.skipped_cells}")
    if result.direction:
        lines.extend(["", f"{result.strike:g} {result.direction.upper()}    {result.expiration}"])
        if result.path:
            path = result.path
            lines.append(f"Path / mirror      {path.path_gex:+,.2f} / {path.mirror_gex:+,.2f} USD")
            lines.append(f"Path thickness     {'Thick' if path.thick else 'Thin'}")
        else:
            lines.append("Path               Unavailable")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="nightwatch-contour", description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--demo", action="store_true", help="Run the synthetic 105 call example")
    source.add_argument("--file", type=Path, help="Read a local JSON snapshot")
    source.add_argument("--ticker", help="Request a Nightwatch snapshot using GEX_API_KEY")
    parser.add_argument("--direction", choices=("call", "put"), type=str.lower)
    parser.add_argument("--strike", type=float)
    parser.add_argument("--expiration", type=date.fromisoformat, metavar="YYYY-MM-DD")
    parser.add_argument("--score", action="store_true", help="Show the structural score and matching factors")
    parser.add_argument("--json", action="store_true", help="Emit machine-readable output")
    args = parser.parse_args(argv)
    contract = (args.direction, args.strike, args.expiration)
    if any(x is not None for x in contract) and not all(x is not None for x in contract):
        parser.error("Supply --direction, --strike and --expiration together.")
    if args.strike is not None and (not isfinite(args.strike) or args.strike <= 0):
        parser.error("Contract strike must be a positive finite number.")
    try:
        if args.demo:
            label = "Synthetic example"
            snapshot = json.loads(files("nightwatch_contour").joinpath("demo.json").read_text("utf-8"))
            if not args.direction:
                args.direction, args.strike, args.expiration = "call", 105, "2026-09-25"
        elif args.file:
            label = "Local file"
            snapshot = json.loads(args.file.read_text("utf-8"))
        else:
            label = "Nightwatch Data API"
            snapshot = get_heatmap_snapshot(args.ticker)
        result = analyze_heatmap(
            snapshot, direction=args.direction, strike=args.strike, expiration=args.expiration
        )
    except (ValueError, SnapshotError, OSError) as exc:
        parser.error(str(exc))
    assessment = assess_structure(result) if args.score else None
    if args.json:
        payload = result.to_dict()
        if args.score:
            payload["structural_score"] = assessment.to_dict() if assessment else None
        print(json.dumps(payload, indent=2, allow_nan=False))
    else:
        print(_report(result, label, not args.demo))
        if args.score:
            print(f"Structural score   {assessment or 'Unavailable'}")
            if assessment:
                for reason in assessment.reasons:
                    print("  · " + _label(reason).replace(" gex ", " GEX "))
    return 0
