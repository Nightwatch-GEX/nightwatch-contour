"""Five static formations, ordered by precedence when patterns overlap."""

from __future__ import annotations

from dataclasses import dataclass

from .profile import StrikeRow, infer_strike_spacing

MATERIAL = 0.25
STRONG = 0.50
BAND_PCT = 0.05
MIN_RUN = 3


@dataclass(frozen=True)
class Formation:
    name: str
    position: str | None = None
    also_present: tuple[str, ...] = ()


def _speed_bump(band: list[StrikeRow], spot: float, spacing: float) -> str | None:
    runs: list[list[float]] = []
    run: list[float] = []
    for row in band:
        if row.net_gex <= 0 or row.strength < MATERIAL:
            run = []
            continue
        if not run or row.strike - run[-1] > spacing * (1 + 1e-9):
            run = []
            runs.append(run)
        run.append(row.strike)

    def priority(r: list[float]) -> tuple[bool, int, float]:
        distance = max(r[0] - spot, spot - r[-1], 0.0)
        return distance > 0, -len(r), distance

    best = min((r for r in runs if len(r) >= MIN_RUN), key=priority, default=None)
    if not best:
        return None
    if best[0] <= spot <= best[-1]:
        return "contains_spot"
    return "above" if best[0] > spot else "below"


def _range_bound(band: list[StrikeRow], spot: float) -> bool:
    def strongest(rows):
        return max(rows, key=lambda r: (r.strength, -abs(r.strike - spot)), default=None)

    low = strongest(r for r in band if r.strike < spot)
    high = strongest(r for r in band if r.strike > spot)
    if not low or not high or min(low.strength, high.strength) < STRONG:
        return False
    return all(
        row.strength < MATERIAL for row in band if low.strike < row.strike < high.strike
    )


def classify_formation(profile: list[StrikeRow], spot: float) -> Formation:
    """Select a primary pattern and report other matches in detector order."""
    band = [r for r in profile if spot * (1 - BAND_PCT) <= r.strike <= spot * (1 + BAND_PCT)]
    if not band:
        return Formation("out_of_band")

    bump = _speed_bump(band, spot, infer_strike_spacing(profile))
    above = max((r.strength for r in band if r.strike > spot and r.net_gex > 0), default=0)
    below = max((r.strength for r in band if r.strike < spot and r.net_gex > 0), default=0)

    matches: list[tuple[int, str, str | None]] = []
    if bump:
        matches.append((1 if bump == "contains_spot" else 4, "speed_bump", bump))
    if _range_bound(band, spot):
        matches.append((2, "range_bound", None))
    if above >= STRONG and below < MATERIAL:
        matches.append((3, "cliff", "above"))
    elif below >= STRONG and above < MATERIAL:
        matches.append((3, "springboard", "below"))

    if not matches:
        return Formation("unstructured")
    _, primary, position = min(matches)
    others = tuple(name for _, name, _ in matches if name != primary)
    return Formation(primary, position, others)
