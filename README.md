# Polymarket 策略研究 Skills

本仓库收录两份 Hermes 风格的研究 skill，整理作者在 Polymarket 上做过的两套策略：BTC Up/Down 5 分钟，以及以北京最高温为主的气温桶市场。

这是研究与复盘记录，不是可运行的交易机器人，也不是投资建议。文档不承诺这些规则仍有或曾经有可重复的优势，也不包含密钥、钱包或服务器登录信息。

## 目录

- [`polymarket-btc-5m/`](polymarket-btc-5m/SKILL.md) — BTC 5 分钟：双核架构（Brain 下单、Gateway 只做数据）、订单簿三层过滤、价格锚定、退出规则与采集结果
- [`polymarket-weather/`](polymarket-weather/SKILL.md) — 气温市场：集合预报映射、Top 3 双层仓位、翻倍出本与逐次减桶；含参考脚本 `scripts/bucket_mapper.py`

每个 skill 目录都有一份 `SKILL.md` 作为入口，细节在各自的 `references/` 里。两套研究都按双核来写，不要把后来为了省资源写下的单核变体当成定稿。

## 如何使用

1. 克隆本仓库。
2. 把 `polymarket-btc-5m` 和 `polymarket-weather` 两个目录放到 Hermes（或其他兼容工具）的 skills 搜索路径中。
3. 阅读时从各目录的 `SKILL.md` 开始。需要映射气温桶概率时，可直接使用或改写 `polymarket-weather/scripts/bucket_mapper.py`（纯 Python，不依赖 numpy）。

不要用本仓库去连接交易所账户或部署实盘。若要按这些规格重写实现，凭证只能从环境变量读取，且不要写入仓库。

## 许可

以 MIT 许可证发布，见 [LICENSE](LICENSE)。
