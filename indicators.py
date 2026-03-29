"""
技术指标模块：ATR、EMA、摆点识别
纯 Python 实现，不依赖 TA-Lib
"""
import numpy as np
import pandas as pd
from typing import Tuple


# ===========================================================================
# ATR（标准 Wilder 平滑）
# ===========================================================================
def calc_atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """
    返回 Wilder ATR series，与 pandas_ta / TA-Lib 等效：
    TR = max(H-L, |H-PC|, |L-PC|)
    ATR = Wilder EMA of TR（用 SMA 种子初始化）
    """
    high = df["high"].values
    low = df["low"].values
    close = df["close"].values
    n = len(high)

    tr = np.zeros(n)
    tr[0] = high[0] - low[0]
    for i in range(1, n):
        hl = high[i] - low[i]
        hc = abs(high[i] - close[i - 1])
        lc = abs(low[i] - close[i - 1])
        tr[i] = max(hl, hc, lc)

    # Wilder ATR：用 SMA 前 period 根做种子，再做指数移动平均
    atr = np.zeros(n)
    atr[period - 1] = tr[:period].mean()
    alpha = 1.0 / period
    for i in range(period, n):
        atr[i] = atr[i - 1] + alpha * (tr[i] - atr[i - 1])
    return pd.Series(atr, index=df.index)


# ===========================================================================
# EMA
# ===========================================================================
def calc_ema(series: pd.Series, len: int) -> pd.Series:
    """返回指数移动平均线。"""
    return series.ewm(span=len, adjust=False).mean()


# ===========================================================================
# 摆点识别（Pivot Low）
# ===========================================================================
def find_pivot_lows(df: pd.DataFrame,
                    pivot_left: int = 3,
                    pivot_right: int = 3) -> pd.Series:
    """
    返回布尔 Series，长度为 len(df)，True 表示该 bar 为已确认摆点低点。

    定义：i 为 pivot_low 当且仅当
      low[i] < low[i-k]，对所有 k in [1, pivot_left]
      low[i] <= low[i+k]，对所有 k in [1, pivot_right]
    摆点在 i + pivot_right 之后才视为"已确认"（即在 i+pivot_right 及之后才标记 True）。

    实际计算时，向前看 pivot_right，确保右侧已确认。
    """
    n = len(df)
    low = df["low"].values
    is_pivot = np.zeros(n, dtype=bool)

    # i 可标记的位置：需要右侧有 pivot_right 个 bar
    for i in range(pivot_left, n - pivot_right):
        # 左侧检查
        ok_left = all(low[i] < low[i - k] for k in range(1, pivot_left + 1))
        if not ok_left:
            continue
        # 右侧检查（i+pivot_right 之后才生效，这里用 <= 确认）
        ok_right = all(low[i] <= low[i + k] for k in range(1, pivot_right + 1))
        if not ok_right:
            continue
        is_pivot[i] = True

    return pd.Series(is_pivot, index=df.index)


# ===========================================================================
# 摆点低点列表（已确认，仅用于支撑区构造）
# ===========================================================================
def get_confirmed_pivot_lows(df: pd.DataFrame,
                             pivot_left: int = 3,
                             pivot_right: int = 3,
                             lookback: int = 200) -> pd.DataFrame:
    """
    返回已确认摆点低点 DataFrame：[date, low, bar_idx]
    仅用于构造支撑区，每次调用实时计算。
    """
    n = len(df)
    low = df["low"].values
    dates = df["date"].values

    records = []
    for i in range(pivot_left, n - pivot_right):
        ok_left = all(low[i] < low[i - k] for k in range(1, pivot_left + 1))
        if not ok_left:
            continue
        ok_right = all(low[i] <= low[i + k] for k in range(1, pivot_right + 1))
        if not ok_right:
            continue
        records.append({"bar_idx": i, "date": dates[i], "low": low[i]})

    if not records:
        return pd.DataFrame(columns=["bar_idx", "date", "low"])

    pivots = pd.DataFrame(records)

    # 限制在最近 lookback 根 bar 内
    if len(pivots) > lookback:
        pivots = pivots.iloc[-lookback:]

    return pivots.reset_index(drop=True)


# ===========================================================================
# 支撑密集区聚类
# ===========================================================================
def build_support_zones(pivot_df: pd.DataFrame,
                        atr_value: float,
                        merge_dist_factor: float = 0.25,
                        min_touches: int = 3,
                        max_zone_width_factor: float = 0.8,
                        max_age_bars: int = 150,
                        current_bar: int = 0) -> list:
    """
    将已确认摆点低点聚类为支撑密集区。

    参数：
        pivot_df     : 摆点低点 DataFrame
        atr_value    : 当前 ATR[t-1]
        current_bar  : 当前 bar 索引（用于计算 age）

    返回 list of dict:
        zone_low, zone_high, zone_mid, touch_count, last_touch_bar
    """
    if pivot_df.empty:
        return []

    merge_dist = merge_dist_factor * atr_value
    max_width = max_zone_width_factor * atr_value

    prices = pivot_df.sort_values("low")["low"].values
    bars = pivot_df.sort_values("low")["bar_idx"].values

    clusters = []
    current_cluster = [prices[0]]
    current_bars = [bars[0]]

    for i in range(1, len(prices)):
        if prices[i] - current_cluster[0] <= merge_dist:
            current_cluster.append(prices[i])
            current_bars.append(bars[i])
        else:
            clusters.append((current_cluster, current_bars))
            current_cluster = [prices[i]]
            current_bars = [bars[i]]
    clusters.append((current_cluster, current_bars))

    zones = []
    for cluster_prices, cluster_bars in clusters:
        touch_count = len(cluster_prices)
        if touch_count < min_touches:
            continue
        zone_low = min(cluster_prices)
        zone_high = max(cluster_prices)
        zone_width = zone_high - zone_low
        if zone_width > max_width:
            continue
        last_touch_bar = int(max(cluster_bars))
        age = current_bar - last_touch_bar
        if age > max_age_bars:
            continue
        zone_mid = np.mean(cluster_prices)
        zones.append({
            "zone_low": zone_low,
            "zone_high": zone_high,
            "zone_mid": zone_mid,
            "zone_width": zone_width,
            "touch_count": touch_count,
            "last_touch_bar": last_touch_bar,
        })

    return zones
