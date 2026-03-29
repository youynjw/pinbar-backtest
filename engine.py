"""
事件驱动回测引擎
- 严格按 K 线顺序执行
- 先更新指标，再判定信号，再撮合挂单/持仓
"""
import time
from dataclasses import dataclass, field
from typing import Optional

import numpy as np
import pandas as pd

from config import BacktestConfig
from data_loader import load_data
from strategy import PinBarStrategy


@dataclass
class Trade:
    entry_bar: int
    exit_bar: int
    entry_price: float
    exit_price: float
    pnl_pct: float
    exit_reason: str
    hold_bars: int
    ts_code: str = ""
    signal_date: Optional[object] = None


@dataclass
class BacktestResult:
    ts_code: str
    trades: list
    total_bars: int
    params: dict
    equity_dates: list = field(default_factory=list)
    equity_curve: list = field(default_factory=list)
    max_drawdown: float = 0.0
    sharpe: float = 0.0
    win_rate: float = 0.0
    profit_factor: float = 0.0
    avg_hold_days: float = 0.0
    total_return: float = 0.0
    annual_return: float = 0.0
    num_trades: int = 0
    num_wins: int = 0
    num_losses: int = 0


def run_backtest(ts_code: str,
                 df: pd.DataFrame,
                 params: dict,
                 initial_cash: float = 100_000.0) -> BacktestResult:
    """
    单标的事件驱动回测。

    每根 bar t 执行顺序：
      1. update_indicators(df, t)     # t-1 及更早数据更新 ATR/EMA
      2. strategy.on_bar_close(df, t)   # 收盘后判定信号，生成挂单
      3. apply_pending_orders          # 挂单撮合（止损/止盈/入场/撤单）
      4. apply_positions                # 持仓撮合（止损/止盈）
      5. 收盘后更新 equity
    """

    strategy = PinBarStrategy(params)

    # 预热：需要足够数据计算指标
    warmup = (params["atr_len"] + params["trend_ma_len"]
              + params["pivot_left"] + params["pivot_right"])
    if len(df) <= warmup:
        raise ValueError(f"数据不足，需要 > {warmup} 根K线（当前 {len(df)}）")

    # equity 记录
    equity = [initial_cash]
    equity_dates = [str(df.iloc[warmup]["date"])[:10]]

    # 收盘后信号列表（用于生成最终 closed_trades）
    _all_closed = []   # list of dict

    # -------- 主循环 --------
    for t in range(warmup, len(df)):

        # 步骤1：用 t-1 及更早数据更新指标
        strategy.update_indicators(df, t)

        # 步骤2：bar t 收盘，判定信号，生成挂单（从 t+1 开始生效）
        new_orders = strategy.on_bar_close(df, t)
        strategy.pending_orders.extend(new_orders)

        # 步骤3：处理挂单（在 bar t 盘中撮合）
        #  可能的 exit_reason: stop_loss / take_profit / entry_filled / expired / cancelled
        for ex in strategy.apply_pending_orders(df, t):
            _all_closed.append(ex)
            if ex["exit_reason"] == "entry_filled":
                # 入场成功，不产生资金变动，持仓已在 strategy.positions 中
                pass
            else:
                # 止损/止盈/过期/取消 → 产生资金变动
                cash_delta = initial_cash * ex["pnl_pct"]
                equity.append(equity[-1] + cash_delta)
                equity_dates.append(str(df.iloc[t]["date"])[:10])

        # 步骤4：处理持仓（在 bar t 盘中撮合）
        for ex in strategy.apply_positions(df, t):
            _all_closed.append(ex)
            cash_delta = initial_cash * ex["pnl_pct"]
            equity.append(equity[-1] + cash_delta)
            equity_dates.append(str(df.iloc[t]["date"])[:10])

        # 步骤5：收盘后（收尾处理）
        # 无交易时 equity 沿用上一日

    # -------- 最后一根 bar：强平所有持仓 --------
    last_t = len(df) - 1
    last_close = float(df.iloc[last_t]["close"])
    for pos in list(strategy.positions):
        pnl_pct = (last_close - pos["entry_price"]) / pos["entry_price"]
        equity.append(equity[-1] + initial_cash * pnl_pct)
        equity_dates.append(str(df.iloc[last_t]["date"])[:10])
        _all_closed.append({
            "entry_bar": pos["entry_bar"],
            "exit_bar": last_t,
            "entry_price": pos["entry_price"],
            "exit_price": last_close,
            "pnl_pct": pnl_pct,
            "exit_reason": "end_of_data",
            "hold_bars": last_t - pos["entry_bar"],
            "signal_date": pos.get("signal_date"),
            "ts_code": ts_code,
        })

    # -------- 计算绩效指标 --------
    trades = [Trade(**ex) for ex in _all_closed if ex["exit_reason"] != "entry_filled"]

    equity_arr = np.array(equity)
    peak = np.maximum.accumulate(equity_arr)
    drawdown = (equity_arr - peak) / peak * 100
    max_dd = float(drawdown.min()) if len(drawdown) > 1 else 0.0

    pnl_pcts = [t.pnl_pct for t in trades]
    wins = [p for p in pnl_pcts if p > 0]
    losses = [p for p in pnl_pcts if p <= 0]

    num_trades = len(trades)
    num_wins = len(wins)
    num_losses = len(losses)
    win_rate = num_wins / num_trades if num_trades > 0 else 0.0

    gross_win = sum(wins)
    gross_loss = abs(sum(losses)) if losses else 0.0
    profit_factor = float("inf") if gross_loss == 0 else gross_win / gross_loss

    avg_hold = float(np.mean([t.hold_bars for t in trades])) if trades else 0.0
    total_return = (equity[-1] - initial_cash) / initial_cash * 100

    n_days = len(df)
    ann_return = ((equity[-1] / initial_cash) ** (252.0 / n_days) - 1) * 100 if n_days > 0 else 0.0

    if len(equity_arr) > 2:
        daily_rets = np.diff(equity_arr) / equity_arr[:-1]
        std_daily = np.std(daily_rets)
        sharpe = float(np.mean(daily_rets) / std_daily * np.sqrt(252)) if std_daily > 0 else 0.0
    else:
        sharpe = 0.0

    return BacktestResult(
        ts_code=ts_code,
        trades=trades,
        total_bars=len(df),
        params=params,
        equity_dates=equity_dates,
        equity_curve=[float(v) for v in equity],
        max_drawdown=max_dd,
        sharpe=sharpe,
        win_rate=win_rate,
        profit_factor=profit_factor,
        avg_hold_days=avg_hold,
        total_return=total_return,
        annual_return=ann_return,
        num_trades=num_trades,
        num_wins=num_wins,
        num_losses=num_losses,
    )
