"""Strike profiles and key levels derived from signed dealer GEX."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date

Cells = dict[tuple[float, date], float]


@dataclass(frozen=True)
class StrikeRow:
    strike: float
    net_gex: float
    strength: float


@dataclass(frozen=True)
class Level:
    strike: float
    net_gex: float
    position: str


@dataclass(frozen=True)
class KeyLevels:
    dominant_wall: Level | None
    peak_positive_gex: Level | None


def _aggregate(cells: Cells, after: date | None = None) -> dict[float, float]:
    totals: dict[float, float] = defaultdict(float)
    for (strike, expiration), net in cells.items():
        if after is None or expiration > after:
            totals[strike] += net
    return dict(totals)


def build_strike_profile(cells: Cells) -> list[StrikeRow]:
    """Sum across all expirations, including same-day contracts, before normalizing."""
    totals = _aggregate(cells)
    peak = max(map(abs, totals.values()), default=0)
    return [
        StrikeRow(strike, net, abs(net) / peak if peak else 0.0)
        for strike, net in sorted(totals.items())
    ]


def infer_strike_spacing(profile: list[StrikeRow]) -> float:
    gaps = Counter(
        round(b.strike - a.strike, 4) for a, b in zip(profile, profile[1:])
    )
    gaps.pop(0, None)
    return gaps.most_common(1)[0][0] if gaps else 0.0


def identify_key_levels(cells: Cells, session: date, spot: float) -> KeyLevels:
    """Rank signed sums by strike, excluding expirations on or before the session."""
    totals = _aggregate(cells, after=session)
    if not any(totals.values()):
        return KeyLevels(None, None)

    def level(strike: float) -> Level:
        position = "above" if strike > spot else "below" if strike < spot else "at_spot"
        return Level(strike, totals[strike], position)

    dominant = max(totals, key=lambda k: abs(totals[k]))
    positive = max(totals, key=totals.__getitem__)
    return KeyLevels(level(dominant), level(positive) if totals[positive] > 0 else None)
