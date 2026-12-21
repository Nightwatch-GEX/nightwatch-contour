"""Compare three contracts on the same synthetic grid. No API key required."""

from importlib.resources import files
import json

from nightwatch_contour import analyze_heatmap, assess_structure

snapshot = json.loads(files("nightwatch_contour").joinpath("demo.json").read_text("utf-8"))
print("Synthetic snapshot  ·  spot 100  ·  expiry 2026-09-25")
print("Contract     Formation      Path GEX    Mirror GEX    Path     Score")
for direction, strike in [("call", 102), ("call", 105), ("put", 95)]:
    result = analyze_heatmap(
        snapshot, direction=direction, strike=strike, expiration="2026-09-25"
    )
    label = str(assess_structure(result) or "Unavailable")
    print(
        f"{strike:>3} {direction:<6}   {result.formation:<12} "
        f"{result.path.path_gex:>11,.0f}  {result.path.mirror_gex:>12,.0f}    "
        f"{'thick' if result.path.thick else 'thin':<9}{label}"
    )
