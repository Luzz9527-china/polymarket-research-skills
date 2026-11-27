# 价格锚定

写任何依赖价格的逻辑前先读本页。四种价格职责不同，不能互相替代。

## 四种价格

| 名称 | 来源 | 用途 | 禁止说法 |
|------|------|------|----------|
| Chainlink strike | 本 5 分钟窗口开盘时的 Chainlink 价（可缓存） | 结算基准；`strike_price` | 「Binance strike」「现价 strike」 |
| Chainlink 现价 | 实时 oracle 最新一轮，短 TTL | 防狙击、方向项、相对 strike 的偏移 | 「把缓存里最大的 key 当现价」「把 strike 当现价」 |
| Binance mid | 现货中间价 | 只用于短周期动量、收益率、执行参考 | 「结算价」「Chainlink 现价」 |
| Polymarket Up 价 | Up token 中间价（0–1），即市场隐含 Up 概率 | 和模型概率比较 | 把它当成 BTC 美元价 |

铁律：**strike ≠ Chainlink 现价**。strike 在窗口开盘时钉死；oracle 现价盘中一直在变。

## 信号里各用哪一个

在综合信号世代（后来已从主路径退役）里，职责是这样分的：

```
expected_up_prob
  ├─ 动量项：只用 Binance 的 30s / 60s / 120s 回报
  └─ 贴 strike 方向项：Chainlink 现价 vs strike（实时，不是缓存）

prob_alpha_discrepancy = expected_up_prob − pm_up_implied_prob
  → 这是概率差，不是 BTC 美元差

net_edge = |signal_strength| − 点差成本 − 滑点成本
  → 这是入场门槛，不是 |BTC − strike|
```

禁止把 `net_edge` 理解成「现货离 strike 有多远」，也禁止把 `prob_alpha` 理解成「Chainlink 和 strike 的价差」。

## 不经过综合信号链的模块

| 模块 | 判断 | 必须用的锚 |
|------|------|------------|
| 末 5 秒防狙击 | 最后 5 秒且 \|CL 现价 − strike\| < 5 美元则卖出；现价不可用时才用 edge 代理 | Chainlink 现价 vs strike |
| Strike Continuation（后来退役） | \|CL 现价 − strike\| ≥ 400 美元、剩余时间 ≤ 180 秒、方向对齐 | 无 Chainlink 现价则不准入场；禁止改用 Binance 偏移 |
| Execution-Aware 入场门槛（后来退役） | 综合信号与 net_edge | 不受上面两个模块替代 |

## 缓存事故（2026-06-04）

资料记录过一次错误实现：所谓「Chainlink 现价」读的是历史缓存里排序后的某一条，实际比实时 oracle 滞后约 90 分钟。防狙击如果拿过期价格跟 strike 比，等于在看旧图。

正确约定：

- **现价**：实时 oracle，进程内短 TTL，过期或失败返回空，由调用方降级
- **strike**：窗口开盘查询，可以使用为此目的准备的缓存
- 缓存不得再被当成「现在的 Chainlink 价」
