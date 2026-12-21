"""Optional, non-cumulative scores for a single heatmap observation."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from .analysis import HeatmapAnalysis


@dataclass(frozen=True)
class StructuralScore:
    score: Literal[-1, 0, 1]
    reasons: tuple[str, ...] = ()

    @property
    def status(self) -> str:
        return {-1: "penalty", 0: "neutral", 1: "boost"}[self.score]

    def __str__(self) -> str:
        points = f"{self.score:+d}" if self.score else "0"
        return f"{points}  {self.status.upper()}"

    def to_dict(self) -> dict:
        return {"status": self.status, "score": self.score, "reasons": list(self.reasons)}


def assess_structure(result: HeatmapAnalysis) -> StructuralScore | None:
    """Return one score per contract, or None if the required observations are missing."""
    if result.direction is None:
        return None

    formation = result.formation
    wall = result.key_levels.dominant_wall
    negative_below = wall is not None and wall.net_gex < 0 and wall.strike <= result.spot
    reasons = []

    if result.direction == "call":
        path = result.path
        if path is None or path.strike_count == 0:
            return None
        if path.thick:
            if formation == "cliff":
                reasons.append("cliff")
            if negative_below:
                reasons.append("negative_wall_at_or_below_spot")
            if reasons:
                return StructuralScore(-1, ("thick_path", *reasons))
        else:
            peak = result.key_levels.peak_positive_gex
            if formation == "springboard" and peak and peak.position == "above":
                return StructuralScore(1, ("springboard", "peak_positive_gex_above_spot", "thin_path"))
    else:
        if formation == "speed_bump":
            reasons.append("speed_bump")
        if wall and wall.net_gex > 0 and wall.strike > result.spot:
            reasons.append("positive_wall_above_spot")
        if reasons:
            return StructuralScore(-1, tuple(reasons))
        if wall is None:
            return None
        if formation != "out_of_band" and negative_below:
            return StructuralScore(1, ("no_primary_speed_bump", "negative_wall_at_or_below_spot"))

    # A wall can establish a penalty even when the formation band is empty.
    return None if formation == "out_of_band" else StructuralScore(0)
