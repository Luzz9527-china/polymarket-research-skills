# Chainlink Delta 概率模型（仅设计文档）

2026-06-07 的文档把它写成：要在双核上用 Chainlink 对 Chainlink 的 delta，经 smoothstep 和 PAVA 校准，替换 PTB gap sniper。

这是研究过程中的未落地方案。公开材料里没有找到 `smoothstep`、`PAVA`、`calibrate_probability`、`DELTA_SKIP` 一类实现。2026-06-09 的 Brain 入场代码是 `slow_strategy.py` 里的 Regime-Aware Late Window Snipe（到期前约 30–60 秒，用模型概率与盘口之差决定方向）。因此，不要把 delta 写成「已经替换 PTB、并成为实现过的主路径」。下面只保存当时文档里的设计，供对照，不是现行规则。

核心约束（若按文档实现）：**delta 必须是 Chainlink 对 Chainlink**，不要用 Binance 现价去减 Chainlink strike，否则会把基差噪声写进概率。

## 文档中的信号

```
delta = chainlink_live_now - price_to_beat    # 对齐后的锚定，实际读取时常用 strike_price
delta_ratio = abs(delta) / price_to_beat

raw_p = smoothstep(delta_ratio)               # 四段阈值
calibrated_p = isotonic_PAVA(raw_p)           # 样本足够后才校准
```

资料提醒：从 Redis 对齐快照时，字段名可能是 `strike_price` 而不是 `price_to_beat`，不能假设两个键都存在。

## 四段 smoothstep（资料中的阈值）

| delta_ratio | raw_p |
|-------------|-------|
| 0 → 0.05% | 50% → 89% |
| 0.05% → 0.10% | 89% → 94% |
| 0.10% → 0.20% | 94% → 96.5% |
| 0.20% → 0.50% | 96.5% → 99.5% |
| 超过 0.50% | 封顶约 99.9% |

这些映射来自当时的设计记录，不是经过充分样本外验证的「真实概率」。文档中的 PAVA 校准要求最少约 30 个样本，调整幅度有上限。

## 文档中的入场门（按记录中的顺序）

1. strike 锚定有效
2. Chainlink 现价和 strike 已就绪
3. 快照足够新鲜（资料中的上限约 30 秒）
4. 距离窗口结束不少于约 10 秒
5. `|delta_ratio|` 不低于最小位移（约 0.05%）
6. 买卖价差不超过约 4%
7. 校准后概率不低于约 55%
8. `edge = P(win) - limit_price` 不低于约 1.5%

## 文档中的限价方式

为了减少逆选择：

- **动量模式**（`delta_ratio > 0.20%`）：更主动，靠进队列，但仍受 ask 约束
- **回归模式**（`delta_ratio ≤ 0.20%`）：挂在 best bid，偏被动

订单类型记录为带过期时间的 GTD；GTC 不能带过期。

## 与退出的关系

文档写：末 5 秒且 `|Chainlink 现价 - strike| < 5` 美元则防狙击离场，否则持有到结算。退出规则的终版见 `exit-strategy.md`。

## 文档中记录过的缺陷：DOWN 方向误读 UP 盘口

资料在 2026-06-07 记录过：计算限价和边时，无论方向如何，都读取 Up token 的买卖一。于是 DOWN 单的限价会用 UP 的盘口，常常高于 DOWN 的实际 ask，结果变成立即按卖一成交；边的计算也用了错误的参照价。拟定修法是买 DOWN 时改读 DOWN 的买卖一。

因为没有找到这份 delta 实现，这个问题不能当成「已经修好」。若按文档重写，必须把方向盘口当成一开始就要避开的坑。
