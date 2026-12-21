# Nightwatch Contour

**美股期权 GEX 热力图的 Python 分析库，由 Nightwatch 夜航社开发。**

Nightwatch Contour 是一个开源参考工具，用来读取做市商 GEX（Gamma 敞口）热力图。给它一张“行权价 × 到期日”的数据表，它会识别热力图的结构形态，找出主导墙和正 GEX 最大的行权价，并算出现价到任意一张 CALL 或 PUT 行权价之间的净 GEX。

> **仅供参考。** 它只按固定规则描述一张图的结构，不预测价格，不是交易信号，也不构成投资建议。

[English](README.md) · [判定规则（英文）](docs/methodology.md) · [热力图教学](https://docs.yehangshe.com/heatmap/overview) · [Data API](https://docs.yehangshe.com/api/introduction) · [MCP 接入](https://docs.yehangshe.com/mcp/overview)

## 一眼看懂

| | |
|---|---|
| 输入 | 按行权价和到期日排列的做市商净 GEX，可以用自己的文件，也可以取自 Nightwatch Data API |
| 输出 | 形态、关键行权价、合约路径和可选的结构评分，支持 Python 对象、文本和 JSON |
| 环境 | Python 3.9 及以上，无第三方依赖 |
| 联网 | 默认离线，只有取实时快照时才联网 |
| 协议 | Apache-2.0 |

## 先离线试一下

不需要账号和密钥，在仓库根目录运行：

```sh
PYTHONPATH=src python3 -m nightwatch_contour --demo
```

## 同一张图，三张合约

同一张热力图，从不同行权价看过去并不一样。现价 100 美元，三张合约都在 2026 年 9 月 25 日到期。

| 合约 | 现价到行权价的净 GEX | 另一侧同样宽度的净 GEX | 路径 | 结构评分 |
|---|---:|---:|---|---|
| 102 CALL | +1,000 万美元 | +1,500 万美元 | 薄 | 0 中性 |
| 105 CALL | +9,000 万美元 | −8,500 万美元 | 厚 | −1 减分 |
| 95 PUT | −9,000 万美元 | +9,500 万美元 | 薄 | +1 加分 |

105 CALL 的路径包含 105 处的 +8,000 万美元，另一侧同样宽的区间又碰到了 95 处的负主导墙。102 CALL 两边都没碰到。“厚”表示通往行权价一侧的净 GEX 大于另一侧。

```sh
PYTHONPATH=src python3 examples/compare_contracts.py
```

## 结构评分

> **回测与过拟合风险**　这套结构评分规则来自我们对最近两年 Heatmap 历史数据的回测，存在过拟合风险。回测中我们发现，部分减分（`PENALTY`）信号的盈利表现可能优于加分（`BOOST`）信号。
>
> 分享这套评分是为了提供研究思路，不建议直接照搬。使用前，请结合自己的完整交易系统进行回测和复盘，对比加入评分前后的表现。

两张 CALL 都能看到现价下方 95 处的负主导墙。105 CALL 的路径厚，满足减分组合。102 CALL 的路径薄，结果为中性。95 PUT 的加分来自震荡主形态和现价下方的负主导墙。

```sh
PYTHONPATH=src python3 -m nightwatch_contour --demo --score
```

```text
Structural score   -1  PENALTY
  · Thick path
  · Negative wall at or below spot
```

在 Python 中调用 `assess_structure(result)`，或在命令行加上 `--score`，即可复用已有快照。每张合约只记一次分，命中时列出依据。分数只标注结构，不代表概率或交易建议。缺少必要数据时留空。详见[评分规则](docs/methodology.md#structural-score)。

## 五种热力图形态

| 形态 | 图上的样子 |
|---|---|
| 减速带 | 至少三个相邻行权价都有较大的正 GEX |
| 震荡结构 | 现价上下各有一个强行权价，中间没有大的 |
| 悬崖结构 | 现价上方有强正 GEX，下方没有较大的正 GEX |
| 跳板结构 | 现价下方有强正 GEX，上方没有较大的正 GEX |
| 无序结构 | 现价附近有数据，但看不出结构 |

形态只描述敞口分布在哪里，不预测方向。具体阈值见[判定规则](docs/methodology.md)。

## 读取自己的 GEX 数据

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install .
nightwatch-contour --file src/nightwatch_contour/demo.json --direction put --strike 95 --expiration 2026-09-25
```

```python
import json
from pathlib import Path

from nightwatch_contour import analyze_heatmap, assess_structure

snapshot = json.loads(Path("src/nightwatch_contour/demo.json").read_text("utf-8"))
result = analyze_heatmap(snapshot, direction="call", strike=105, expiration="2026-09-25")
print(result.formation)                        # range_bound
print(result.key_levels.dominant_wall.strike)  # 95.0
print(result.path.path_gex)                    # 90000000.0
assessment = assess_structure(result)
print(assessment.to_dict() if assessment else None)  # score = -1, status = "penalty"
```

只传入数据、不填合约，就只分析整张图。

## 接入 SPX、SPY、QQQ 等美股实时数据

这个库免费。实时快照来自 [Nightwatch Data API](https://docs.yehangshe.com/api/introduction)，包含在 Nightwatch Pro 订阅中。在[账户页](https://yehangshe.com/app/account/api)生成密钥，设为环境变量 `GEX_API_KEY`，然后运行：

```sh
nightwatch-contour --ticker SPY
```

每个到期日最多返回正负各十个行权价，取自最近一个已完成的五分钟区间。网页热力图显示的格子更多，结果可能不同。

## 给 AI 助手使用（MCP）

Nightwatch 提供托管的 MCP 服务，Claude Code、Cursor 等客户端用同一个密钥就能查询美股期权 GEX 数据：

```sh
claude mcp add --transport http yehangshe https://mcp.yehangshe.com/mcp \
  --header "Authorization: Bearer $GEX_API_KEY"
```

## 常见问题

### 它会计算 GEX 吗？

不会。它只读取你提供的数据，或 Nightwatch Data API 返回的数据。

### 能用在 0DTE 期权上吗？

部分可以。形态识别包含当天到期的数据；关键价位和合约路径只计算之后到期的数据，所以当天到期的合约没有路径结果。

### 这是交易信号吗？

不是。它只描述你给的这张图是什么结构，不预测涨跌，也不下单。

## 后续计划

之后还会有新的分析模块，计划也发布在这个仓库。关注 Releases 可以收到更新。

## 关于 Nightwatch 夜航社

[Nightwatch 夜航社](https://yehangshe.com/)提供美股期权做市商 GEX 热力图、0DTE 关键价位和市场数据 API，支持中文和英文。

敞口数据为估算值，不构成投资建议。期权和期货交易可能损失本金。

Copyright 2026 Nightwatch Labs, LLC。本项目采用 [Apache-2.0](LICENSE) 协议，协议不包含 Nightwatch 名称与标识的使用授权。
