# Pin Bar 支撑区回踩做多策略 - 回测框架

基于策略规格书 v1.1 实现的事件驱动回测引擎。

## 项目结构

```
pinbar-backtest/
├── config.py        # 全部策略参数（可一键修改）
├── data_loader.py   # 数据加载（Tushare / SQLite）
├── indicators.py    # 技术指标（ATR, EMA, 摆点识别, 支撑区聚类）
├── strategy.py      # 策略信号逻辑（Pin Bar 判定、支撑区匹配）
├── engine.py        # 事件驱动回测引擎（严格按 K 线顺序执行）
├── analytics.py     # 绩效指标计算
├── main.py          # 主入口（默认参数 + 第一轮验证）
└── README.md
```

## 快速运行

```bash
cd ~/.openclaw/projects/pinbar-backtest
python3 main.py
```

## 参数配置

所有参数集中在 `config.py` 的 `DEFAULT_PARAMS` / `RELAXED_PARAMS` 字典中，修改后重新运行 `main.py` 即可。

**规格书默认参数**（规格书 v1.1 精确值）→ `DEFAULT_PARAMS`
**宽松参数**（用于演示验证）→ `RELAXED_PARAMS`（main.py 默认使用）

主要参数说明：

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `trend_ma_len` | 趋势 EMA 周期 | 50 |
| `min_touches` | 支撑区最小触碰次数 | 3 |
| `zone_tolerance_factor` | 区域容差（×ATR） | 0.15 |
| `entry_mode` | 入场方式 | `junction_level` |
| `rr_multiple` | 风险收益比 | 2.0 |

## 核心设计

- **无未来数据泄露**：信号 K 线不参与自身支撑区构造；指标使用 t-1 及更早数据
- **严格事件顺序**：每根 K 线先更新指标 → 构造支撑区 → 判定信号 → 挂单 → 撮合
- **支持撮合**：限价入场单、止损单、止盈单；3 根 K 线未成交自动撤单
- **不依赖 TA-Lib**：纯 Python + pandas + numpy 实现

## 数据源

- 默认从本地 SQLite（`~/.openclaw/projects/a-share-backtest/data/astock.db`）加载
- 支持直接调用 Tushare API（需网络）
