---
name: polymarket-btc-5m
description: "记录一套在 Polymarket BTC Up/Down 5 分钟市场上做过的策略与采集研究。目标架构是双核（Brain 下单、Gateway 只做数据），订单簿入场采用三层过滤。这是研究记录，不是交易建议，也不承诺存在优势。"
version: 1.2.0
license: MIT
platforms: [linux, macos]
metadata:
  hermes:
    category: research
    tags: [polymarket, btc-5m, regime, chainlink, orderbook, dual-core, research]
---

# Polymarket BTC 5 分钟策略（研究记录）

本 skill 记录 2026 年在 Polymarket BTC Up/Down 5 分钟市场上做过的策略与采集实验。**不是投资建议，也不承诺这些规则仍有或曾经有可重复的优势。**

完整可运行的机器人源码并不成套。这里只保留策略规格、硬约束和实证结果，便于复盘或按目标架构重写。不要把不同世代的规则、或后来为了省资源写下的变体，叠成一套「最终可跑系统」。

## 何时使用

- 需要理解这套 BTC 5 分钟策略是怎么演进的，以及哪一条才是研究方向
- 要按双核职责和三层订单簿过滤重写逻辑
- 分析「贴锚定震荡窗 / Binance 大偏离窗」与订单簿信号的关系
- 核对价格锚定、退出规则或已知缺陷，避免把已退役模块或失败的简化当成定稿

不要用本 skill 去启动实盘、连接钱包，或把这里的阈值当成仍然有效的优势。

## 架构与入场原则

这套研究的目标架构是双核：Brain + Gateway + Redis。

- **Gateway 只做数据**：拉盘口与行情，把对齐快照写入 Redis。不做方向决策，也不自己下单。
- **Brain 负责决策并自己下单**：读 Redis 快照，完成入场判断，向 CLOB 下单并管理仓位。

约 2026-06-06 的文档曾把分工写成「Brain 只发信号，Gateway 执行」。2026-08 的配置改为 Brain 自己下单、Gateway 只做数据（`brain_owns_execution`）。本 skill 按后一口径描述双核职责。

**订单簿入场应同时看多重因素**，而不是谁便宜买谁：

1. 订单簿不平衡对齐（imbalance）
2. TickVelocity（价格速度 / 加速度）
3. 不平衡持续性（imba_persist）

这三层过滤应落在 Brain 的判断里，Gateway 只提供盘口数据。它们最初出现在 `window_book_flip` 路径上，但研究方向仍是双核，而不是把 Gateway 做成单体交易进程。

项目里后来出现过两个不应当成定稿的变体：

- **省资源的单核变体**：关掉 Brain / Redis，改由单体 Gateway 自己跑 `window_book_flip`（策略包名 `decay_flip_210`）。这是为了少跑一个进程，不是研究方向。
- **一次失败的简化**：2026-08-15 的 `gateway_window_flip.py` 与测试（`picks_cheaper_side`、`no_tilt`）拿掉了三层过滤，只买更便宜的一侧。这不是最终设计。同路径的快循环和报警后来还改到 2026-10-15。

详见 `references/architecture.md`、`references/window-book-flip.md`。

## 一次采集记录（2026-06-14）

按当时文档，约 23 小时 40 分钟的 Phase 3 采集是在三层过滤下进行的：

- 产生 180 个入场信号，其中 93 个已结算
- 胜率 **17.2%**（16 胜 / 77 负），合计盈亏 **-$35.82**
- 平均盈利约 +$2.57，平均亏损约 -$1.00
- `imba_persist` 门控命中率约 99%
- 6 月 14 日单日极差：1 胜 / 31 负，约 -$24.31

当时的判断是：即便做了三层订单簿过滤，也压不过这个拥挤市场的噪音；人工按结算方向猜测并不明显更差。这是一条采集结论，说明 5 分钟市场很难做，也是后来转向天气等更薄品种的背景。它并不推翻「研究方向是双核、入场正道是三层过滤」。

更早的结果不要和这条混读，详见 `references/results.md`。

## 策略演进（不可混用）

规则是分代替换的。后面出现的实现，不一定等于研究方向的定稿。

| 阶段 | 大约时间 | 核心想法 | 后来怎么看 |
|------|----------|----------|------------|
| Markov + Kelly | 2026-05 | 用近 200 根 5 分钟 K 线的方向持续性决定 UP/DOWN，分数凯利下单 | 回测证明 0.87 阈值永远不会触发；即使降到 0.51–0.55，优势也极薄。已放弃作为主路径 |
| Execution-Aware 综合信号 + LLM 入场门 | 2026-06 初 | `expected_up_prob` 与市场隐含概率的差，再加动量/VWAP，经硬规则和 LLM 门后入场 | 双核架构上线后，从主路径退役 |
| PTB gap sniper + 1 美分蜘蛛网 | 2026-06-06 | 现货相对 price-to-beat 的缺口；文档中 Gateway 还挂过 1¢ 限价网 | 8 月配置把 PTB 标成遗留仓位的止盈止损。蜘蛛网没有对应实现。不要写成已被 delta 实现替换 |
| Chainlink delta 概率模型 | 2026-06-07 文档 | 用 Chainlink 对 Chainlink 的 delta，经 smoothstep 和 PAVA 校准 | 只有设计文档，未见实现。不要当成已落地的主路径。见 `references/chainlink-delta.md` |
| Late Window Snipe | 2026-06-09 | Brain 在到期前约 30–60 秒，用 alpha（模型概率与盘口之差）决定方向 | 当时双核 Brain 侧仍在使用的入场实现，不是本 skill 所记的入场正道 |
| 三层过滤的订单簿信号 | 2026-06 中旬文档与采集 | imbalance + TickVelocity + imba_persist，再决定是否买某一侧 | **入场判断的正道**，应放在双核的 Brain 侧 |
| 单体 Gateway + 只买更便宜一侧 | 2026-08 至 10 月 | 关掉 Brain/Redis；入场改为选 ask 更低的一侧 | 省资源的权宜之计，加上一次失败的简化，**不是最终定稿** |

早期是单进程快/慢双循环；2026-06-06 起改为双核。双核职责以 2026-08 口径为准，见上文。

## 价格锚定铁律

四种价格不能混用。写信号、退出或结算逻辑前，先读 `references/price-anchors.md`。

| 名称 | 用途 | 禁止当作 |
|------|------|----------|
| Chainlink strike | 本窗口开盘钉死的结算基准 | 不是盘中现价，也不是 Binance 价 |
| Chainlink 现价 | 盘中 oracle 最新轮询，用于防狙击和方向项 | 不是缓存里最旧的一条，也不是 strike |
| Binance mid | 短周期动量、收益率、执行参考 | 不是结算价，也不是 Chainlink 现价 |
| Polymarket Up 价 | Up token 的隐含概率（0–1） | 不是 BTC 美元价 |

结算以 Chainlink 窗口结束价相对 strike 为准，不是以盘中 Polymarket 展示价为准。贴锚定时，最后零点几秒的扫单可能让盘口和结算不一致。

## 制度划分

| 系统标签 | 交易者叫法 | 规则 |
|----------|------------|------|
| `TIGHT` | 贴锚定震荡窗 | `distance_to_strike <= 150` 美元 |
| `TRENDING` | Binance 大偏离窗 | `distance_to_strike > 150` 美元 |

`distance_to_strike = abs(binance_mid - strike)`。制度用于给综合信号加权、调整 alpha 阈值，以及事后分析。订单簿三层过滤本身按盘口因素判断方向，不靠这个划分来入场；分析时仍可对照制度。假设与检验方式见 `references/regimes.md`。

## 入场正道：三层订单簿过滤

正道不是「谁便宜买谁」。先看盘口多重因素，再决定能不能进、进哪一侧。

窗口打开后扫描 CLOB。某一侧 token 的 ask 低于阈值（常见记录为 0.35）只是入场的价格条件之一，还要通过三层过滤：

1. **订单簿不平衡对齐**（默认 `|imbalance| >= 0.30`）：只允许与不平衡方向一致的一侧入场；不平衡过弱则整笔跳过。`imbalance = (bid_depth - ask_depth) / (bid_depth + ask_depth)`，通常用 Up token 盘口。
2. **TickVelocity**：记录 Up mid 的短窗速度与加速度。若入场方向上价格仍在加速离开，则跳过，避免接飞刀。
3. **不平衡持续性（imba_persist）**：最近样本的不平衡需持续，用来过滤大户撤单造成的假信号。

常见观察参数（名称以 `POLYMARKET_WBF_` 为前缀，实现时以配置为准）：单笔约 1 USDC，止盈倍数 1.5。入场时间窗在资料里有两套配置，并未统一：库内默认曾是开窗后 0–50 秒，`decay_flip_210` 配置覆盖为 0–90 秒。完整参数、分阶段结果，以及「只买更便宜一侧」为何不是定稿，见 `references/window-book-flip.md`。

## 其他曾出现过的规则（摘要）

详细公式在对应参考文件中。这里只保留「曾经是什么」，避免被当成现行清单。

- **Markov + Kelly**：持续性 = `(p_up|up + p_down|down) / 2`。原阈值 0.87；数据最大值约 0.5747。25% 凯利、1–5 USDC、日限额 20 USDC。见 `references/results.md`。
- **Execution-Aware 综合信号**：`prob_alpha_discrepancy = expected_up_prob - pm_up_implied_prob`。由动量、错价、VWAP、趋势确认加权，TIGHT 再乘 1.08，截断在 ±0.10，再扣点差和滑点得到 `net_edge`。日志字段 `alpha_discrepancy` 经常其实是概率差，不是美元差。见 `references/execution-aware-signal.md`。
- **LLM 入场门 V4**：强信号由 Python 硬规则直接通过或拒绝；只有约 0.015–0.025 的边界情况才问模型，不确定则放行。后来从主路径移除。对应源文件未包含在本仓库中。
- **Late Window Snipe**（2026-06-09 的 Brain 实现）：到期前约 30–60 秒，用 alpha 决定 UP/DOWN；TRENDING 时还要求与 Chainlink 相对 strike 的方向一致。这是当时双核上仍在用的 Brain 入场，不是本 skill 所记的入场正道。
- **Chainlink delta**（仅文档）：`delta = chainlink_live - strike`（必须是 Chainlink 对 Chainlink），再经 smoothstep 和 PAVA 校准。未见实现，不能写成已经替换 PTB 的主路径。见 `references/chainlink-delta.md`。
- **PTB gap sniper**：文档中曾用 `|binance_mid - price_to_beat|` 等条件入场。8 月配置将其标为遗留仓位的止盈止损，而不是现行入场。

## 退出规则（v3 终版）

退出规则改过多次。早期版本会在到期前卖掉已经看对的仓位，把本该拿到 1.00 的单子锁在 0.55 附近；后来又发现到期前 10–30 秒的止损，会把正确方向的仓位在微波动里割掉。

**终版只保留防狙击，其余持有到结算：**

| 层 | 时间 | 触发 | 动作 |
|----|------|------|------|
| 边锚定防狙击 | 最后 ≤10 秒 | `\|edge\| < 0.008`（价格贴近 0.50） | 卖出 |
| Chainlink 贴近防狙击 | 最后 ≤5 秒 | `\|Chainlink 现价 - strike\| < 5` 美元 | 卖出 |
| 其他时候 | — | — | 持有到结算，拿满 1.00 或承受 0 |

Chainlink 现价必须走实时 oracle，不能读过期缓存。若现价不可用，才退回用边做代理。详见 `references/exit-strategy.md`。

window_book_flip 另有自己的止盈倍数（默认 1.5x）和基于 PTB 偏离的止损；早期采集里如果没有 Chainlink，这类止损实际上不会生效。

## 硬约束

- 按双核来理解和重实现：Brain 自己下单，Gateway 只做数据，不在 Gateway 里做独立的方向决策。
- 订单簿入场按三层过滤来写，不要把「只买更便宜一侧」当成最终设计。
- 不要把不同世代的入场规则同时当作主路径，也不要把单体 Gateway 的权宜实现写成研究定稿。
- 不要把 Execution-Aware 综合信号、LLM 门、Markov/Kelly、Strike Continuation 加回已经退役它们的架构。
- 不要把未见实现的 Chainlink delta 写成已落地的主路径。
- strike、Chainlink 现价、Binance mid、PM 隐含概率禁止互相代换。
- 结算看 Chainlink 窗口结束价，不看最后一刻的盘口展示。
- 本 skill 不含密钥、钱包、服务器登录信息。任何实现都必须从环境变量读取凭证，且不要把凭证写入仓库。
- 实盘前需要交易所授权与抵押到账；文档只提醒有这类前提，不提供授权脚本或账户细节。
- 研究模式（只采集、不改策略参数、不自我学习）与交易模式必须分开。采集期间不要改阈值。

## 已知缺陷与未闭环问题

这些是资料里已经写明的问题。未写明「已修复并验证」的，一律视为开放缺口。

- **一份简化实现与正道不一致**：2026-08-15 的 `gateway_window_flip.py` 没有三层过滤，测试还在验证「选更便宜一侧」。重写时应按正道把过滤放回 Brain 侧，而不是继续那份简化。
- **Chainlink delta 未见实现**：只有 2026-06-07 的设计文档；2026-06-09 的 Brain 路径是 Late Window Snipe。文档还记录过 DOWN 单误读 UP 盘口的缺陷与修法，但既然实现未见，就不能当成已关闭的问题。
- **入场窗配置不统一**：资料中并存 0–50 秒与 0–90 秒两套数字。
- **慢扫描错过 alpha 峰值**：快循环约 7 秒记录到的概率差可以冲到 0.85，5 分钟慢扫描经常只看到 0.03–0.14。
- **盈亏口径不统一**：三层过滤 Phase 1 干跑曾出现「胜率约 40% 但结算标记为正」；Phase 3 采集则以显著负结果收场。两者不能直接对比后宣称策略已被验证。
- **历史胜率矩阵（WinRateTable）和 flip-stop** 只在对外部公开仓库的调研里作为候选，没有证据表明已经做成并纳入主路径。
- **不是可运行的完整交易系统**：本 skill 只提供规格与结果，源码并不成套，也缺少运行数据。不要把它当成可直接启动的机器人。
- 资料中的部分微实盘亏损，被归因于过早止损而不是方向全错；这不能外推成「方向模型本身有稳定优势」。

## 参考

- `references/architecture.md` — 双核目标架构与职责（Brain 下单、Gateway 只做数据）
- `references/window-book-flip.md` — 三层过滤正道，以及「只买更便宜一侧」为何不是定稿
- `references/price-anchors.md` — 价格锚定宪法
- `references/regimes.md` — TIGHT / TRENDING 假设与检验
- `references/chainlink-delta.md` — 仅存于文档的 delta 设计（未见实现）
- `references/execution-aware-signal.md` — 已退役的综合信号链
- `references/exit-strategy.md` — 退出规则如何改到终版
- `references/results.md` — 回测、干跑与采集结果（含口径说明）
