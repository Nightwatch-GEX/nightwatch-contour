"""Signed path comparisons for a single contract."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from .profile import Cells


@dataclass(frozen=True)
class PathAnalysis:
    path_gex: float
    mirror_gex: float
    strike_count: int
    thick: bool


def analyze_path(
    cells: Cells, session: date, spot: float, direction: str, strike: float, expiration: date
) -> PathAnalysis | None:
    """Compare signed sums in equal-width windows. Spot belongs to the mirror."""
    width = abs(strike - spot)
    path = mirror = 0.0
    strikes: set[float] = set()
    has_expiration = False
    for (k, exp), net in cells.items():
        if not session < exp <= expiration:
            continue
        has_expiration = True
        if direction == "call":
            on_path = spot < k <= strike
            on_mirror = spot - width <= k <= spot
        else:
            on_path = strike <= k < spot
            on_mirror = spot <= k <= spot + width
        if on_path:
            path += net
            strikes.add(k)
        elif on_mirror:
            mirror += net
    if not has_expiration:
        return None
    return PathAnalysis(path, mirror, len(strikes), path > mirror)
