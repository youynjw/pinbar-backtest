"""
策略信号模块：Pin Bar 支撑区回踩做多策略 v1.1
严格按规格书顺序执行，每根K线先更新指标，再判定信号
"""
import numpy as np
import pandas as pd
from indicators import calc_atr, calc_ema, get_confirmed_pivot_lows, build_support_zones


class PinBarStrategy:
    """
    事件驱动策略：
    - 每根 bar 按顺序执行：更新指标 → 构造支撑区 → 判定信号
    - 信号在 bar 收盘后确认，从下一根开始挂单
    - 无未来数据泄露
    """

    def __init__(self, params: dict):
        self.p = params
        self.reset()

    def reset(self):
        """每次回测开始前重置状态"""
        self.pending_orders = []   # 未成交挂单列表
        self.positions = []         # 持仓列表（简化：每笔独立持仓）
        self.closed_trades = []    # 已平仓交易
        self.signals = []          # 所有信号记录

        # 指标 series（随 bar 逐步填充）
        self._atr = None
        self._ema = None

    # ------------------------------------------------------------------
    # 每根K线前段：使用 t-1 及更早数据更新指标
    # ------------------------------------------------------------------
    def update_indicators(self, df: pd.DataFrame, t: int):
        """在读取 bar t 之前，先用 t-1 及更早数据更新 ATR/EMA。"""
        if t <= self.p["atr_len"]:
            return
        lookback_slice = df.iloc[:t]  # 只用 t 之前的数据
        self._atr = calc_atr(lookback_slice, period=self.p["atr_len"])
        self._ema = calc_ema(lookback_slice["close"], len=self.p["trend_ma_len"])

    def get_atr(self, t: int) -> float:
        """返回 ATR[t-1]（当前 bar 的 ATR 还未确认）。"""
        if self._atr is None or t > len(self._atr):
            return np.nan
        return float(self._atr.iloc[t - 1])

    def get_ema(self, t: int) -> float:
        """返回 EMA[t-1]。"""
        if self._ema is None or t > len(self._ema):
            return np.nan
        return float(self._ema.iloc[t - 1])

    # ------------------------------------------------------------------
    # 支撑区构造（仅用已确认摆点）
    # ------------------------------------------------------------------
    def build_zones_for_bar(self, df: pd.DataFrame, t: int) -> list:
        """在 bar t 收盘后构造支撑区（不包含 t 本身作为摆点候选）。"""
        atr_t = self.get_atr(t)
        if np.isnan(atr_t) or atr_t <= 0:
            return []

        # 取 t-1 及更早的已确认摆点
        pivot_df = get_confirmed_pivot_lows(
            df.iloc[:t],                          # 不包含 t
            pivot_left=self.p["pivot_left"],
            pivot_right=self.p["pivot_right"],
            lookback=self.p["sr_lookback_bars"],
        )
        return build_support_zones(
            pivot_df,
            atr_value=atr_t,
            merge_dist_factor=self.p["merge_distance_factor"],
            min_touches=self.p["min_touches"],
            max_zone_width_factor=self.p["max_zone_width_factor"],
            max_age_bars=self.p["max_age_bars"],
            current_bar=t,
        )

    # ------------------------------------------------------------------
    # Pin Bar 判定
    # ------------------------------------------------------------------
    def is_bullish_pin_bar(self, row: pd.Series, atr_t: float) -> bool:
        """判定 bar t(row) 是否满足 Bullish Pin Bar 定义。"""
        p = self.p
        h, lo, c, o = row["high"], row["low"], row["close"], row["open"]

        range_val = h - lo
        if range_val <= 0 or atr_t <= 0:
            return False

        body = abs(c - o)
        body_high = max(o, c)
        body_low = min(o, c)
        upper_wick = h - body_high
        lower_wick = body_low - lo
        body_mid = (body_high + body_low) / 2.0
        candle_mid = (h + lo) / 2.0

        min_range = p["min_range_factor"] * atr_t

        # 1. 振幅条件
        if range_val < min_range:
            return False

        # 2. 实体比例条件
        body_ratio = body / range_val
        if body_ratio < p["min_body_ratio"] or body_ratio > p["max_body_ratio"]:
            return False

        # 3. 长下影线条件
        if lower_wick / body < p["min_long_wick_body_ratio"]:
            return False
        if lower_wick / range_val < p["min_long_wick_range_ratio"]:
            return False

        # 4. 短上影线条件
        if upper_wick / range_val > p["max_opposite_wick_ratio"]:
            return False

        # 5. 实体位于上部条件
        if body_low < h - p["body_end_ratio"] * range_val:
            return False

        return True

    # ------------------------------------------------------------------
    # 趋势过滤
    # ------------------------------------------------------------------
    def passes_trend_filter(self, t: int, close_t: float) -> bool:
        """上升趋势过滤：close > EMA && EMA 上行。"""
        p = self.p
        if not p["trend_filter_enabled"]:
            return True
        ema_t = self.get_ema(t)
        ema_past = self.get_ema(t - p["trend_slope_lookback"])
        if np.isnan(ema_t) or np.isnan(ema_past):
            return False
        return (close_t > ema_t) and (ema_t > ema_past)

    # ------------------------------------------------------------------
    # 支撑区附近判定
    # ------------------------------------------------------------------
    def is_near_zone(self, row: pd.Series, zone: dict, atr_t: float) -> bool:
        """判断 bar 是否靠近支撑区。"""
        p = self.p
        h, lo, c, o = row["high"], row["low"], row["close"], row["open"]
        body_high = max(o, c)
        body_low = min(o, c)
        body_mid = (body_high + body_low) / 2.0
        candle_mid = (h + lo) / 2.0
        zone_tol = p["zone_tolerance_factor"] * atr_t

        zl = zone["zone_low"]
        zh = zone["zone_high"]

        # 中点靠近
        is_mid_near = (candle_mid >= zl - zone_tol) and (candle_mid <= zh + zone_tol)

        # 实体靠近
        body_mid_near = (body_mid >= zl - zone_tol) and (body_mid <= zh + zone_tol)
        body_overlap = (body_high >= zl - zone_tol) and (body_low <= zh + zone_tol)
        is_body_near = body_mid_near or body_overlap

        return is_mid_near or is_body_near

    # ------------------------------------------------------------------
    # 收盘方向过滤
    # ------------------------------------------------------------------
    def passes_direction_filter(self, row: pd.Series) -> bool:
        """收盘方向过滤。"""
        p = self.p
        mode = p["direction_filter_mode"]
        if mode == 0:
            return True
        h, lo, c, o = row["high"], row["low"], row["close"], row["open"]
        range_val = h - lo
        if range_val <= 0:
            return False
        close_pos = (c - lo) / range_val
        if mode == 1:
            return close_pos >= p["min_close_pos_ratio"]
        elif mode == 2:
            return c > o
        return True

    # ------------------------------------------------------------------
    # 入场价格计算
    # ------------------------------------------------------------------
    def calc_entry_price(self, row: pd.Series) -> float:
        """根据 entry_mode 计算入场价。"""
        p = self.p
        h, lo, o, c = row["high"], row["low"], row["open"], row["close"]
        body_high = max(o, c)
        body_low = min(o, c)
        range_val = h - lo
        if p["entry_mode"] == "pullback_half":
            return body_low + 0.5 * range_val
        else:  # junction_level
            return body_low

    # ------------------------------------------------------------------
    # 止损止盈
    # ------------------------------------------------------------------
    def calc_stop_loss(self, row: pd.Series, atr_t: float) -> float:
        buf = self.p["stop_buffer_factor"] * atr_t
        return row["low"] - buf

    def calc_take_profit(self, entry_price: float, stop_loss: float, atr_t: float = 0.0) -> float:
        risk = entry_price - stop_loss
        if risk <= 0:
            return entry_price + self.p["rr_multiple"] * atr_t  # fallback
        return entry_price + self.p["rr_multiple"] * risk

    # ------------------------------------------------------------------
    # 信号检测（bar t 收盘后调用）
    # ------------------------------------------------------------------
    def on_bar_close(self, df: pd.DataFrame, t: int) -> list:
        """
        在 bar t 收盘后执行：
        1. 判定信号（趋势+PinBar+支撑区+收盘过滤）
        2. 生成挂单（从 t+1 开始生效）

        返回新挂单列表
        """
        row = df.iloc[t]
        atr_t = self.get_atr(t)
        if np.isnan(atr_t) or atr_t <= 0:
            return []

        # 1. 趋势过滤
        if not self.passes_trend_filter(t, row["close"]):
            return []

        # 2. Pin Bar 判定
        if not self.is_bullish_pin_bar(row, atr_t):
            return []

        # 3. 收盘方向过滤
        if not self.passes_direction_filter(row):
            return []

        # 4. 支撑区 + 位置判定
        zones = self.build_zones_for_bar(df, t)
        near_zones = [z for z in zones if self.is_near_zone(row, z, atr_t)]
        if not near_zones:
            return []

        # 5. 已有持仓或挂单时，不开新仓
        if not self.p["allow_pyramiding"]:
            if self.has_open_position() or self.has_pending_orders():
                return []

        # 6. 计算交易价格
        entry_price = self.calc_entry_price(row)
        stop_loss = self.calc_stop_loss(row, atr_t)
        take_profit = self.calc_take_profit(entry_price, stop_loss, atr_t)

        # 信号成立
        new_orders = [{
            "type": "buy_limit",
            "entry_price": entry_price,
            "stop_loss": stop_loss,
            "take_profit": take_profit,
            "signal_bar": t,
            "signal_date": df.iloc[t]["date"],
            "atr": atr_t,
            "range": row["high"] - row["low"],
            "zone": near_zones[0],
            "expire_bars": self.p["entry_expire_bars"],
            "bars_active": 0,
        }]

        self.signals.append({
            "signal_bar": t,
            "signal_date": df.iloc[t]["date"],
            "entry_price": entry_price,
            "atr": atr_t,
            "near_zone": near_zones[0],
        })

        return new_orders

    # ------------------------------------------------------------------
    # 持仓/挂单状态查询
    # ------------------------------------------------------------------
    def has_open_position(self) -> bool:
        return len(self.positions) > 0

    def has_pending_orders(self) -> bool:
        return len(self.pending_orders) > 0

    # ------------------------------------------------------------------
    # 订单撮合（由 engine 调用）
    # ------------------------------------------------------------------
    def apply_pending_orders(self, df: pd.DataFrame, t: int) -> list:
        """
        在 bar t 盘中处理挂单：
        - 限价单：价格 >= low 时成交（取 close 模拟）
        - 止损单：价格 <= stop_loss 时触发
        - 止盈单：价格 >= take_profit 时触发
        返回成交列表
        """
        if not self.pending_orders:
            return []

        row = df.iloc[t]
        executed = []
        still_pending = []

        for order in self.pending_orders:
            bars_active = order["bars_active"] + 1
            order["bars_active"] = bars_active

            low_t, high_t = row["low"], row["high"]
            entry = order["entry_price"]
            sl = order["stop_loss"]
            tp = order["take_profit"]
            sig_bar = order["signal_bar"]

            # 1. 止损优先
            if low_t <= sl:
                executed.append({
                    "entry_bar": sig_bar,
                    "exit_bar": t,
                    "entry_price": entry,
                    "exit_price": sl,
                    "pnl_pct": (sl - entry) / entry,
                    "exit_reason": "stop_loss",
                    "hold_bars": t - sig_bar,
                    "ts_code": df.iloc[sig_bar].get("ts_code", ""),
                    "signal_date": order["signal_date"],
                })
                continue

            # 2. 止盈
            if high_t >= tp:
                executed.append({
                    "entry_bar": sig_bar,
                    "exit_bar": t,
                    "entry_price": entry,
                    "exit_price": tp,
                    "pnl_pct": (tp - entry) / entry,
                    "exit_reason": "take_profit",
                    "hold_bars": t - sig_bar,
                    "ts_code": df.iloc[sig_bar].get("ts_code", ""),
                    "signal_date": order["signal_date"],
                })
                continue

            # 3. 限价入场
            if low_t <= entry <= high_t:
                executed.append({
                    "entry_bar": sig_bar,
                    "exit_bar": t,
                    "entry_price": entry,
                    "exit_price": entry,
                    "pnl_pct": 0.0,
                    "exit_reason": "entry_filled",
                    "hold_bars": t - sig_bar,
                    "ts_code": df.iloc[sig_bar].get("ts_code", ""),
                    "signal_date": order["signal_date"],
                })
                # 入场成功 → 创建持仓（下一个 bar 开始跟踪）
                self.positions.append({
                    "entry_bar": t,
                    "entry_price": entry,
                    "stop_loss": sl,
                    "take_profit": tp,
                    "signal_bar": sig_bar,
                    "signal_date": order["signal_date"],
                    "atr": order["atr"],
                })
                continue

            # 4. 撤单：超出有效期
            if bars_active > order["expire_bars"]:
                self.signals[-1]["expired"] = True
                continue

            # 5. 价格先跌破止损缓冲位（失效）
            stop_buffer = self.p["stop_buffer_factor"] * order["atr"]
            invalidation_level = df.iloc[sig_bar]["low"] - stop_buffer
            if low_t <= invalidation_level:
                self.signals[-1]["cancelled_by_stop"] = True
                continue

            # 仍挂单
            order["bars_active"] = bars_active
            still_pending.append(order)

        self.pending_orders = still_pending
        return executed

    def apply_positions(self, df: pd.DataFrame, t: int) -> list:
        """
        在 bar t 盘中处理持仓（止损/止盈追踪）。
        返回平仓列表。
        """
        if not self.positions:
            return []

        row = df.iloc[t]
        low_t, high_t = row["low"], row["high"]
        closed = []

        for pos in list(self.positions):
            sl = pos["stop_loss"]
            tp = pos["take_profit"]

            # 止损
            if low_t <= sl:
                closed.append({
                    "entry_bar": pos["entry_bar"],
                    "exit_bar": t,
                    "entry_price": pos["entry_price"],
                    "exit_price": sl,
                    "pnl_pct": (sl - pos["entry_price"]) / pos["entry_price"],
                    "exit_reason": "stop_loss",
                    "hold_bars": t - pos["entry_bar"],
                    "ts_code": pos.get("ts_code", ""),
                    "signal_date": pos["signal_date"],
                })
                self.positions.remove(pos)
                continue

            # 止盈
            if high_t >= tp:
                closed.append({
                    "entry_bar": pos["entry_bar"],
                    "exit_bar": t,
                    "entry_price": pos["entry_price"],
                    "exit_price": tp,
                    "pnl_pct": (tp - pos["entry_price"]) / pos["entry_price"],
                    "exit_reason": "take_profit",
                    "hold_bars": t - pos["entry_bar"],
                    "ts_code": pos.get("ts_code", ""),
                    "signal_date": pos["signal_date"],
                })
                self.positions.remove(pos)
                continue

        return closed
