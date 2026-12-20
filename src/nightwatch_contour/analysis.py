"""Read a Nightwatch snapshot or a locally prepared grid without network access."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date, datetime, timezone
from math import isfinite
from typing import Any

from .directional import PathAnalysis, analyze_path
from .formation import classify_formation
from .profile import Cells, KeyLevels, build_strike_profile, identify_key_levels


@dataclass(frozen=True)
class HeatmapAnalysis:
    ticker: str | None
    session_date_et: str
    spot: float
    generated_at: str | None
    freshness: str
    skipped_cells: int
    formation: str
    formation_position: str | None
    also_present: tuple[str, ...]
    key_levels: KeyLevels
    direction: str | None
    strike: float | None
    expiration: str | None
    path: PathAnalysis | None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        result = float(value)
    except (ValueError, TypeError, OverflowError):
        return None
    return result if isfinite(result) else None


def _date(value: Any) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value))
    except ValueError as exc:
        raise ValueError("Expected a date in YYYY-MM-DD format.") from exc


def _read_cells(rows: Any) -> tuple[Cells, int]:
    if not isinstance(rows, list):
        raise ValueError("Expected a list of heatmap cells.")
    cells: Cells = {}
    skipped = 0
    for row in rows:
        if not isinstance(row, dict):
            skipped += 1
            continue
        strike = _number(row.get("strike_usd"))
        net = _number(row.get("net_dealer_gex_usd"))
        try:
            expiration = _date(row.get("expiration"))
        except ValueError:
            skipped += 1
            continue
        if strike is None or strike <= 0 or net is None:
            skipped += 1
            continue
        cells[strike, expiration] = net
    if not cells:
        raise ValueError("The snapshot contains no valid cells.")
    return cells, skipped


def _freshness(metadata: Any, generated: str | None) -> str:
    age = _number(metadata.get("data_freshness_seconds")) if isinstance(metadata, dict) else None
    if age is None and generated:
        try:
            stamp = datetime.fromisoformat(generated.replace("Z", "+00:00"))
        except ValueError:
            return "unknown"
        if stamp.tzinfo is not None:
            age = (datetime.now(timezone.utc) - stamp).total_seconds()
    if age is None or age < 0:
        return "unknown"
    return "fresh" if age <= 900 else "stale"


def analyze_heatmap(
    snapshot: dict[str, Any],
    *,
    direction: str | None = None,
    strike: float | None = None,
    expiration: str | date | None = None,
) -> HeatmapAnalysis:
    """Describe a grid, optionally measuring the path of one call or put.

    Accepts the complete snapshot response or its data object. Freshness is
    reported separately so historical grids can be replayed as observations.
    """
    if not isinstance(snapshot, dict):
        raise ValueError("Expected a snapshot object.")
    data = snapshot.get("data", snapshot)
    if not isinstance(data, dict):
        raise ValueError("Missing snapshot data.")
    spot = _number(data.get("spot_usd"))
    if spot is None or spot <= 0:
        raise ValueError("spot_usd must be a positive finite number.")
    session = _date(data.get("session_date_et"))
    cells, skipped = _read_cells(data.get("cells"))
    profile = build_strike_profile(cells)
    formation = classify_formation(profile, spot)
    levels = identify_key_levels(cells, session, spot)

    path = expiry = None
    if any(x is not None for x in (direction, strike, expiration)):
        if not isinstance(direction, str) or direction.strip().lower() not in ("call", "put"):
            raise ValueError("Provide direction (call or put), strike and expiration together.")
        direction = direction.strip().lower()
        strike = _number(strike)
        if strike is None or strike <= 0:
            raise ValueError("Contract strike must be a positive finite number.")
        expiry = _date(expiration)
        if expiry < session:
            raise ValueError("Contract expiration precedes the snapshot session.")
        path = analyze_path(cells, session, spot, direction, strike, expiry)

    generated = data.get("generated_at")
    if not isinstance(generated, str):
        generated = None
    ticker = data.get("ticker")
    return HeatmapAnalysis(
        ticker=ticker if isinstance(ticker, str) else None,
        session_date_et=session.isoformat(),
        spot=spot,
        generated_at=generated,
        freshness=_freshness(snapshot.get("_meta"), generated),
        skipped_cells=skipped,
        formation=formation.name,
        formation_position=formation.position,
        also_present=formation.also_present,
        key_levels=levels,
        direction=direction,
        strike=strike,
        expiration=expiry.isoformat() if expiry else None,
        path=path,
    )
