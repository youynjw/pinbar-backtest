"""
Pin Bar 支撑区回踩做多策略 - 配置参数表 v1.1
所有参数可在此文件统一修改
"""
from dataclasses import dataclass, field


@dataclass
class BacktestConfig:
    # ===== 数据参数 =====
    data_source: str = "tushare"      # tushare 或 csv
    ts_code: str = "000001.SZ"
    start_date: str = "20180101"      # 回测开始（建议不要早于2015，样本更多）
    end_date: str = "20260327"        # 回测结束

    # ===== 趋势过滤参数 =====
    trend_filter_enabled: bool = True
    trend_ma_type: str = "EMA"        # EMA / SMA
    trend_ma_len: int = 50
    trend_slope_lookback: int = 10    # 用于 trend_ma[t] > trend_ma[t-lookback]

    # ===== 支撑区参数 =====
    pivot_left: int = 3               # 左侧摆点窗口
    pivot_right: int = 3              # 右侧确认窗口（>=此值才视为已确认）
    sr_lookback_bars: int = 200       # 支撑区样本回溯范围
    merge_distance_factor: float = 0.25   # 聚类距离 = factor * ATR[t-1]
    min_touches: int = 3             # 最小触碰次数
    max_zone_width_factor: float = 0.8  # 区域最大宽度 = factor * ATR[t-1]
    max_age_bars: int = 150          # 区域最大时效（bar数）

    # ===== ATR 参数 =====
    atr_len: int = 14                 # Wilder ATR 周期

    # ===== Pin Bar 参数 =====
    min_range_factor: float = 0.8     # range >= factor * ATR[t-1]
    min_body_ratio: float = 0.10      # body/range 下限
    max_body_ratio: float = 0.30      # body/range 上限
    min_long_wick_body_ratio: float = 2.0    # lower_wick / body 下限
    min_long_wick_range_ratio: float = 0.55  # lower_wick / range 下限
    max_opposite_wick_ratio: float = 0.20   # upper_wick / range 上限
    body_end_ratio: float = 0.35      # body_low >= high - factor*range

    # ===== 位置参数 =====
    location_mode: str = "mid_or_body"
    zone_tolerance_factor: float = 0.15  # 区域容差 = factor * ATR[t-1]

    # ===== 收盘方向参数 =====
    direction_filter_mode: int = 1    # 0=关闭, 1=要求一定位置, 2=严格阳线
    min_close_pos_ratio: float = 0.60  # (close-low)/range 下限（模式1）

    # ===== 入场参数 =====
    entry_mode: str = "junction_level"  # pullback_half 或 junction_level
    entry_expire_bars: int = 3        # 挂单有效期（bar数）

    # ===== 止损参数 =====
    stop_buffer_factor: float = 0.10  # stop_buffer = factor * ATR[t-1]

    # ===== 止盈参数 =====
    take_profit_mode: str = "rr_fixed"
    rr_multiple: float = 2.0          # RR = 2.0

    # ===== 风控参数 =====
    allow_pyramiding: bool = False    # 不允许金字塔加仓

    # ===== 资金参数 =====
    initial_cash: float = 100_000.0

    # ===== 数据滑点/佣金 =====
    commission_rate: float = 0.0003   # 佣金万3
    slippage_pct: float = 0.0        # 滑点（暂不使用）

    def to_dict(self):
        return {k: getattr(self, k) for k in dir(self)
                if not k.startswith("_") and not callable(getattr(self, k))}


# ---------- 数据源配置 ----------
@dataclass
class DataConfig:
    provider: str = "tushare"
    # tushare token，优先环境变量
    token: str = "8793fbe62c941e7afb1d4cce7d8261f73f0f29d61f3da1dd8321769f"
    # csv 模式路径
    csv_path: str = ""
