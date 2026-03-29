#!/usr/bin/env python3
"""
Pin Bar 支撑区回踩做多策略 - 主入口
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from engine import run_backtest
from data_loader import load_data
from analytics import print_result, print_params


# ============================================================
# 默认参数（策略规格书 v1.1）
# ============================================================
DEFAULT_PARAMS = {
    "atr_len": 14,
    # 趋势过滤
    "trend_filter_enabled": True,
    "trend_ma_type": "EMA",
    "trend_ma_len": 50,
    "trend_slope_lookback": 10,
    # 支撑区
    "pivot_left": 3,
    "pivot_right": 3,
    "sr_lookback_bars": 200,
    "merge_distance_factor": 0.25,
    "min_touches": 3,
    "max_zone_width_factor": 0.8,
    "max_age_bars": 150,
    # Pin Bar
    "min_range_factor": 0.8,
    "min_body_ratio": 0.10,
    "max_body_ratio": 0.30,
    "min_long_wick_body_ratio": 2.0,
    "min_long_wick_range_ratio": 0.55,
    "max_opposite_wick_ratio": 0.20,
    "body_end_ratio": 0.35,
    # 位置
    "location_mode": "mid_or_body",
    "zone_tolerance_factor": 0.15,
    # 收盘方向
    "direction_filter_mode": 1,
    "min_close_pos_ratio": 0.60,
    # 交易
    "entry_mode": "junction_level",   # junction_level / pullback_half
    "entry_expire_bars": 3,
    "stop_buffer_factor": 0.10,
    "take_profit_mode": "rr_fixed",
    "rr_multiple": 2.0,
    "allow_pyramiding": False,
}


# ============================================================
# 宽松参数（用于演示/验证交易逻辑）
# ============================================================
RELAXED_PARAMS = {
    "atr_len": 14,
    "trend_filter_enabled": True,
    "trend_ma_type": "EMA",
    "trend_ma_len": 50,
    "trend_slope_lookback": 10,
    # 支撑区：放宽容差
    "pivot_left": 3,
    "pivot_right": 3,
    "sr_lookback_bars": 200,
    "merge_distance_factor": 0.25,
    "min_touches": 2,           # 2次触碰即有效
    "max_zone_width_factor": 1.5,  # 放宽1.5倍
    "max_age_bars": 300,
    # Pin Bar：保持严格
    "min_range_factor": 0.8,
    "min_body_ratio": 0.10,
    "max_body_ratio": 0.30,
    "min_long_wick_body_ratio": 2.0,
    "min_long_wick_range_ratio": 0.55,
    "max_opposite_wick_ratio": 0.20,
    "body_end_ratio": 0.35,
    # 位置：扩大容差
    "location_mode": "mid_or_body",
    "zone_tolerance_factor": 0.50,   # 5倍容差
    # 收盘方向
    "direction_filter_mode": 1,
    "min_close_pos_ratio": 0.60,
    # 交易
    "entry_mode": "junction_level",
    "entry_expire_bars": 3,
    "stop_buffer_factor": 0.10,
    "take_profit_mode": "rr_fixed",
    "rr_multiple": 2.0,
    "allow_pyramiding": False,
}


def main():
    ts_code = "600519.SH"     # 贵州茅台（波动大，ATR高）
    start_date = "20180101"
    end_date = "20260327"
    initial_cash = 100_000.0

    # ---------- 加载数据 ----------
    print(f"\n加载数据 {ts_code} [{start_date} ~ {end_date}] ...")
    df = load_data(ts_code, start_date, end_date, source="db")
    print(f"共 {len(df)} 根日线，{df['date'].iloc[0].date()} ~ {df['date'].iloc[-1].date()}")

    # ---------- 选择参数 ----------
    # 使用宽松参数（演示用）；规格书默认值会因市场状态过于严格
    params = RELAXED_PARAMS.copy()
    print("\n[使用宽松参数（用于演示验证）]")
    print_params(params)

    # ---------- 运行回测 ----------
    print(f"\n开始回测 ...")
    import time
    t0 = time.time()
    result = run_backtest(ts_code, df, params, initial_cash)
    print(f"回测完成，耗时 {time.time()-t0:.1f}s")

    # ---------- 输出结果 ----------
    print_result(result)

    # ---------- 导出 CSV ----------
    out_csv = os.path.join(os.path.dirname(__file__), "trades_output.csv")
    try:
        with open(out_csv, "w", newline="") as f:
            import csv
            w = csv.writer(f)
            w.writerow(["signal_date", "entry_bar", "exit_bar", "entry_price",
                        "exit_price", "pnl_pct", "hold_bars", "exit_reason"])
            for tr in result.trades:
                w.writerow([
                    str(tr.signal_date)[:10] if tr.signal_date else "",
                    tr.entry_bar, tr.exit_bar,
                    f"{tr.entry_price:.4f}", f"{tr.exit_price:.4f}",
                    f"{tr.pnl_pct*100:.4f}",
                    tr.hold_bars, tr.exit_reason
                ])
        print(f"\n交易明细已保存: {out_csv}")
    except Exception as e:
        print(f"导出失败: {e}")

    return result


if __name__ == "__main__":
    main()
