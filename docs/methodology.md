# How Contour reads a heatmap

[English overview](../README.md) · [中文说明](../README.zh-CN.md) · [Worked example](../examples/compare_contracts.py)

## Input

`analyze_heatmap` accepts the complete API response or its `data` object. A local grid needs three fields.

| Field | Meaning |
|---|---|
| `session_date_et` | US Eastern session date, YYYY-MM-DD |
| `spot_usd` | Positive price of the underlying |
| `cells` | A list of objects with `strike_usd`, `expiration` (YYYY-MM-DD) and signed `net_dealer_gex_usd` |

Supply the expirations present in your grid, beginning with the session date. The last valid cell for a repeated strike and expiration wins. Malformed rows count toward `skipped_cells`. An invalid spot, session date, contract, or grid with no valid cells raises `ValueError`.

The library reads GEX values supplied by the caller. Missing strikes in a sparse snapshot have unknown exposure. A sparse grid can change both the observed spacing and the sums.

## Formations

For each strike, sum signed GEX across **all supplied expirations**, including same-day expirations. Strength is the absolute strike sum divided by the largest absolute strike sum anywhere on the grid. All strengths are zero when every sum is zero.

Evaluate strikes within ±5% of spot, including both boundaries. A material strike has strength ≥25%. A strong strike has strength ≥50%. The first matching row in the following table determines the primary formation.

| Priority | Output | Rule |
|---|---|---|
| 1 | `speed_bump` · 减速带 | A run of at least three adjacent material positive strikes spans spot, including either endpoint. |
| 2 | `range_bound` · 震荡结构 | The strongest strikes strictly above and below spot are both strong, with no material strike between them. Either sign qualifies. Ties favor proximity to spot. |
| 3 | `cliff` · 悬崖结构 | A strong positive strike above spot and no material positive strike below. |
| 3 | `springboard` · 跳板结构 | A strong positive strike below spot and no material positive strike above. |
| 4 | `speed_bump` · 减速带 | A qualifying run lies entirely on one side of spot. |
| 5 | `unstructured` · 无序结构 | The band contains strikes but no pattern matched. |

An empty band returns `out_of_band`. Other matching patterns appear in `also_present`.

Adjacency uses the most frequent positive spacing on the complete sorted strike profile, rounded to four decimals. Ties use the first observed spacing. A run breaks at a gap wider than one such step (with relative tolerance 1e-9), or at a nonqualifying row. Prefer a run spanning spot, then a longer run, then the closer run.

## Key levels

Sum by strike over expirations **strictly after** the session. The largest absolute sum is the dominant wall. The largest strictly positive sum is peak positive GEX. Ties use the first strike encountered. An empty or fully offset future profile has no levels.

Both levels aggregate strikes across dates. The [King node in Dealer Heatmap](https://docs.yehangshe.com/heatmap/structure) refers to a single cell and may be located elsewhere.

## Contract path

Use only expirations later than the session and no later than the contract expiration. Let S be spot, K the target strike, and W the absolute difference between K and S.

| Direction | Path | Mirror |
|---|---|---|
| Call | S < strike ≤ K | S − W ≤ strike ≤ S |
| Put | K ≤ strike < S | S ≤ strike ≤ S + W |

Sum signed GEX in each interval. The path is thick exactly when its sum exceeds the mirror sum. A tie is thin. `strike_count` counts distinct observed strikes on the path. When the date window contains no cells, `path` is null. This always applies to contracts expiring on the session date. For strikes at spot or already in the money the path interval is empty. Interpret this comparison primarily for out-of-the-money contracts.

## Structural score

Call `assess_structure(result)` on an existing contract analysis. Only the primary formation counts. A negative wall at or below spot includes a wall exactly at spot. A positive wall above spot must be strictly higher.

| Direction | +1 `boost` | −1 `penalty` |
|---|---|---|
| Call | Springboard **and** peak positive GEX above spot **and** a thin path | Thick path **and** either a cliff or a negative dominant wall at or below spot |
| Put | The primary formation is not a speed bump **and** the dominant wall is negative and at or below spot | Speed bump **or** a positive dominant wall above spot |

A complete observation matching neither column gets 0 (`neutral`) with an empty list of reasons. Both penalty conditions can match. The score remains −1 and the reasons list includes both. Put scores describe the grid and are shared across strikes and expirations on the same snapshot, including same-day puts.

- Without a contract, the score is unavailable. A call requires a path with at least one observed strike, so a same-day call has no score.
- A wall can independently establish a penalty when the formation band is empty. A primary speed bump can establish a put penalty without a wall. Otherwise an empty band or a missing wall for a put leaves the score unavailable.
- The CLI adds `structural_score` to JSON only with `--score`. The object contains `status`, `score` and `reasons`. Missing scores appear as `None` in Python, `null` in JSON and `Unavailable` in text. Check snapshot freshness separately.

## Snapshot timing and failures

- `freshness` is independent of the pattern. A supplied `_meta.data_freshness_seconds` describes age **at capture**. Otherwise Contour compares a timezone-aware `generated_at` with the current time. Ages from 0 to 900 seconds are `fresh`, greater ages are `stale`, and undetermined ages are `unknown`. Stored metadata does not advance when you reopen a file.
- Historical snapshots remain analyzable. Check the session and timestamp before using a saved result. The demo is a dated, synthetic observation.
- `get_heatmap_snapshot` issues a GET to `https://api.yehangshe.com/v1/derived/heatmap/{ticker}/snapshot`, with a three-second socket timeout. It retries one transport failure or HTTP 502/503/504 without Retry-After after half a second. Other responses raise `SnapshotError`. A rate limit ends the request immediately. No credentials are required for file input.
