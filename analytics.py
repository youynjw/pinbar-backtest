"""
绩效分析模块
"""
from engine import BacktestResult


def print_result(result: BacktestResult):
    """打印单标的回测结果。"""
    t = result
    print(f"\n{'='*55}")
    print(f"  Pin Bar 支撑区回踩做多策略 - 回测报告")
    print(f"{'='*55}")
    print(f"  标的代码     : {t.ts_code}")
    print(f"  回测区间     : {t.total_bars} 根日线")
    print(f"  交易次数     : {t.num_trades} 笔")
    print(f"  盈利次数     : {t.num_wins} 笔")
    print(f"  亏损次数     : {t.num_losses} 笔")
    print(f"  胜率         : {t.win_rate:.1%}")
    print(f"  盈亏比       : {t.profit_factor:.2f}")
    print(f"  平均持仓天数 : {t.avg_hold_days:.1f} 天")
    print(f"  总收益率     : {t.total_return:.2f}%")
    print(f"  年化收益率   : {t.annual_return:.2f}%")
    print(f"  最大回撤     : {t.max_drawdown:.2f}%")
    print(f"  夏普比率     : {t.sharpe:.3f}")
    print(f"{'='*55}")

    if t.trades:
        print("\n--- 交易明细 ---")
        print(f"{'日期':<12} {'方向':>6} {'入场价':>10} {'出场价':>10} "
              f"{'盈亏%':>8} {'持仓天数':>8} {'出场原因':>12}")
        print("-" * 68)
        for tr in t.trades:
            date_str = str(tr.signal_date)[:10] if tr.signal_date else "N/A"
            direction = "做多"
            print(f"{date_str:<12} {direction:>6} "
                  f"{tr.entry_price:>10.4f} {tr.exit_price:>10.4f} "
                  f"{tr.pnl_pct*100:>+7.2f}% {tr.hold_bars:>8d} "
                  f"{tr.exit_reason:>12}")


def print_params(params: dict):
    """打印参数表。"""
    print("\n--- 策略参数 ---")
    cats = {
        "趋势过滤": ["trend_filter_enabled", "trend_ma_len", "trend_slope_lookback"],
        "支撑区": ["pivot_left", "pivot_right", "sr_lookback_bars",
                   "merge_distance_factor", "min_touches", "max_zone_width_factor", "max_age_bars"],
        "Pin Bar": ["min_range_factor", "min_body_ratio", "max_body_ratio",
                    "min_long_wick_body_ratio", "min_long_wick_range_ratio",
                    "max_opposite_wick_ratio", "body_end_ratio"],
        "位置": ["location_mode", "zone_tolerance_factor"],
        "收盘方向": ["direction_filter_mode", "min_close_pos_ratio"],
        "交易": ["entry_mode", "entry_expire_bars", "stop_buffer_factor",
                 "take_profit_mode", "rr_multiple", "allow_pyramiding"],
    }
    for cat, keys in cats.items():
        print(f"\n  [{cat}]")
        for k in keys:
            print(f"    {k:<35}: {params[k]}")


def export_trades_csv(result: BacktestResult, path: str):
    """导出交易明细到 CSV。"""
    import csv
    with open(path, "w", newline="") as f:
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
    print(f"交易明细已导出: {path}")
