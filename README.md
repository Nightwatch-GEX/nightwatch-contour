# Nightwatch Contour

**GEX heatmap analysis for Python, by Nightwatch 夜航社.**

Nightwatch Contour is an open-source Python reference tool for reading dealer gamma exposure (GEX) heatmaps for US options. Give it a grid of strikes and expirations. It returns the heatmap formation, the dominant wall, the strike with the most positive GEX, and the net GEX between spot and any call or put strike.

> **For reference only.** Contour describes a grid using fixed rules. It does not predict prices or produce trading signals, and nothing here is investment advice.

中文：用 Python 读取美股期权 GEX（Gamma 敞口）热力图，标注五种结构形态和关键行权价。仅供参考，不构成投资建议。见[中文说明](README.zh-CN.md)。

[Exact rules](docs/methodology.md) · [What is a GEX heatmap?](https://yehangshe.com/en/gex-heatmap/) · [GEX API](https://yehangshe.com/en/gamma-exposure-api/) · [MCP server](https://yehangshe.com/en/gex-mcp-server/)

## At a glance

| | |
|---|---|
| Input | Net dealer GEX by strike and expiration, from your own file or the Nightwatch Data API |
| Output | Formation, key strikes, contract path and an optional structural score as Python objects, text or JSON |
| Requirements | Python 3.9 or later, no dependencies |
| Network | Offline by default. Only live snapshots use the network |
| License | Apache-2.0 |

## Try it offline

No account or API key needed. Run this from the repository root.

```sh
PYTHONPATH=src python3 -m nightwatch_contour --demo
```

```text
Formation          Range-bound
Also present       Cliff
Dominant wall      95  (-100,000,000.00 USD)
Peak positive GEX  105  (+80,000,000.00 USD)

105 CALL    2026-09-25
Path / mirror      +90,000,000.00 / -85,000,000.00 USD
Path thickness     Thick
```

## One grid, three contracts

The same heatmap looks different from each strike. Spot is $100 and all three contracts expire on September 25, 2026.

| Contract | GEX toward the strike | GEX on the opposite side | Path | Structural score |
|---|---:|---:|---|---|
| 102 call | +$10M | +$15M | Thin | 0 NEUTRAL |
| 105 call | +$90M | −$85M | Thick | −1 PENALTY |
| 95 put | −$90M | +$95M | Thin | +1 BOOST |

The path to the 105 call includes the +$80M strike at 105. An equally wide window on the other side of spot reaches the −$100M wall at 95. The 102 call reaches neither. A path is thick when the GEX toward the strike exceeds the GEX on the opposite side.

```sh
PYTHONPATH=src python3 examples/compare_contracts.py
```

## Structural score

> **Backtesting and overfitting risk.** We developed these scoring rules by backtesting the past two years of heatmap data. The rules may be overfit to that period. Our backtests suggest that some signals labeled `PENALTY` can be more profitable than signals labeled `BOOST`.
>
> Use these rules as a starting point for your own research. Before adopting them, backtest your complete trading system with and without the score and review the trades. We don’t recommend copying the rules as written.

The two calls share the same negative wall at 95. The 105 call has a thick path, so both conditions for a penalty are present. The 102 call has a thin path and stays neutral. The put gets a boost because the primary formation is range-bound and the negative wall is below spot.

```sh
PYTHONPATH=src python3 -m nightwatch_contour --demo --score
```

```text
Structural score   -1  PENALTY
  · Thick path
  · Negative wall at or below spot
```

Use `assess_structure(result)` in Python or add `--score` to the CLI. Each contract gets one label and a list of matching factors. The score describes the pattern. It gives no probability or instruction to trade. Missing observations can leave it unavailable. See the [scoring rules](docs/methodology.md#structural-score).

## Five GEX heatmap formations

| Formation | 中文 | What the grid shows |
|---|---|---|
| Speed bump | 减速带 | Three or more neighbouring strikes with sizeable positive GEX |
| Range-bound | 震荡结构 | Strong strikes above and below spot, with nothing sizeable between them |
| Cliff | 悬崖结构 | A strong positive strike above spot and no sizeable positive strike below |
| Springboard | 跳板结构 | A strong positive strike below spot and no sizeable positive strike above |
| Unstructured | 无序结构 | Strikes near spot, but no pattern |

Formations describe where exposure sits. They do not predict direction. Thresholds and tie-breaks are in the [methodology](docs/methodology.md).

## Use your own GEX data

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install .
```

```python
from nightwatch_contour import analyze_heatmap, assess_structure

grid = {
    "session_date_et": "2026-09-11",
    "spot_usd": 100,
    "cells": [
        {"strike_usd": 95, "expiration": "2026-09-25", "net_dealer_gex_usd": -100_000_000},
        {"strike_usd": 98, "expiration": "2026-09-25", "net_dealer_gex_usd": 10_000_000},
        {"strike_usd": 102, "expiration": "2026-09-25", "net_dealer_gex_usd": 10_000_000},
        {"strike_usd": 105, "expiration": "2026-09-25", "net_dealer_gex_usd": 80_000_000},
    ],
}

result = analyze_heatmap(grid, direction="call", strike=105, expiration="2026-09-25")
print(result.formation)                        # range_bound
print(result.key_levels.dominant_wall.strike)  # 95.0
print(result.path.path_gex)                    # 90000000.0
assessment = assess_structure(result)
print(assessment.to_dict() if assessment else None)  # score = -1, status = "penalty"
```

Leave out the contract to read only the grid. From the command line, use `nightwatch-contour --file snapshot.json`, and add `--json` for machine-readable output.

## Live data for SPX, SPY, QQQ and other US tickers

The library is free. Live snapshots come from the [Nightwatch Data API](https://yehangshe.com/en/gamma-exposure-api/), which is included with a Nightwatch Pro subscription. Set your key as `GEX_API_KEY`.

```python
from nightwatch_contour import analyze_heatmap, get_heatmap_snapshot

snapshot = get_heatmap_snapshot("SPY")
report = analyze_heatmap(snapshot)
print(report.generated_at, report.freshness, report.formation)
```

A snapshot holds up to ten positive and ten negative strikes for each expiration, taken from the latest completed five-minute interval. The web heatmap can show a fuller grid, so results may differ.

## Use Nightwatch data in AI agents (MCP)

Nightwatch also runs a hosted MCP server for options gamma exposure data. It uses the same key and works with Claude Code, Cursor and other MCP clients.

```sh
claude mcp add --transport http yehangshe https://mcp.yehangshe.com/mcp \
  --header "Authorization: Bearer $GEX_API_KEY"
```

Ask the agent for the `dealer_heatmap_snapshot` tool to get heatmap data by expiration. See the [MCP setup guide](https://yehangshe.com/en/gex-mcp-server/).

## FAQ

### What is a GEX heatmap?

A grid of gamma exposure by strike and expiration. Each cell shows the estimated exposure for one strike on one expiration, so you can see whether exposure sits on a single date or spans several.

### Does Contour calculate gamma exposure?

No. It reads GEX values that you supply or that the Nightwatch Data API returns.

### Does it show the call wall, put wall or gamma flip?

Not under those names. It reports the dominant wall and the strike with the most positive GEX, both taken from the grid you supply. They can sit at different strikes from the levels on other GEX charts.

### Does it work for 0DTE options?

Partly. Formations include same-day expirations. Key levels and contract paths use later expirations only, so a 0DTE contract has no path. For same-day levels, see [0DTE GEX levels](https://yehangshe.com/en/0dte-gex-levels/).

### Is this a trading signal?

No. It describes the structure of the grid you give it. It does not forecast returns or place orders.

## What comes next

More analysis modules are planned for this repository. Watch its releases to hear about them.

## Development

```sh
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

## About Nightwatch

[Nightwatch 夜航社](https://yehangshe.com/en/) provides dealer GEX heatmaps, 0DTE levels and a market data API for US options, in English and Simplified Chinese.

Exposure figures are estimates. Nothing here is investment advice. Options and futures trading can result in the loss of principal.

Copyright 2026 Nightwatch Labs, LLC. Licensed under [Apache-2.0](LICENSE). The license does not cover the Nightwatch name or marks.
