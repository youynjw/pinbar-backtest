"""
数据加载模块：从 Tushare 或 CSV 加载 OHLCV 数据
"""
import os
import sqlite3
from datetime import datetime
from typing import Optional

import pandas as pd

# 默认 token
TOKEN = os.environ.get("TUSHARE_TOKEN", "8793fbe62c941e7afb1d4cce7d8261f73f0f29d61f3da1dd8321769f")

# 默认数据库路径（复用了之前的 SQLite）
DB_PATH = os.path.join(os.path.dirname(__file__), "..", "a-share-backtest", "data", "astock.db")


def load_ohlcv_from_db(ts_code: str, start_date: str, end_date: str) -> pd.DataFrame:
    """
    从本地 SQLite 数据库加载日线数据。
    表结构：daily_price(ts_code, trade_date, open, high, low, close, vol, amount, ...)
    返回 DataFrame，按 trade_date 升序排列。
    """
    conn = sqlite3.connect(DB_PATH, timeout=30)
    df = pd.read_sql(
        """
        SELECT trade_date as date, open, high, low, close, vol
        FROM daily_price
        WHERE ts_code = ? AND trade_date >= ? AND trade_date <= ?
        ORDER BY trade_date ASC
        """,
        conn,
        params=[ts_code, start_date, end_date],
        parse_dates=["date"],
    )
    conn.close()
    if df.empty:
        raise ValueError(f"数据库中无数据：{ts_code} [{start_date} ~ {end_date}]")
    # 确保数值类型
    for col in ["open", "high", "low", "close", "vol"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df["vol"] = df["vol"] / 100  # 手→股（原始数据是手）
    df = df.dropna(subset=["open", "high", "low", "close"])
    df = df.reset_index(drop=True)
    return df


def load_ohlcv_from_tushare(ts_code: str, start_date: str, end_date: str) -> pd.DataFrame:
    """
    直接从 Tushare Pro API 拉取日线数据（adj=None，原始复权价）。
    """
    import tushare as ts

    pro = ts.pro_api(TOKEN)
    df = pro.daily(ts_code=ts_code, start_date=start_date.replace("-", ""),
                   end_date=end_date.replace("-", ""), adj=None)
    if df is None or df.empty:
        raise ValueError(f"Tushare 无数据：{ts_code} [{start_date} ~ {end_date}]")
    df = df.rename(columns={
        "trade_date": "date",
        "vol": "vol",
    })
    df["date"] = pd.to_datetime(df["date"], format="%Y%m%d")
    for col in ["open", "high", "low", "close", "vol"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df[["date", "open", "high", "low", "close", "vol"]].sort_values("date").reset_index(drop=True)
    return df


def load_data(ts_code: str, start_date: str, end_date: str,
               source: str = "db") -> pd.DataFrame:
    """
    统一加载接口。
    source='db'    → 从本地 SQLite（快速，推荐）
    source='tushare' → 从 Tushare API（实时，需网络）
    """
    if source == "db":
        try:
            return load_ohlcv_from_db(ts_code, start_date, end_date)
        except Exception as e:
            print(f"[WARN] DB加载失败，切换Tushare: {e}")
            return load_ohlcv_from_tushare(ts_code, start_date, end_date)
    else:
        return load_ohlcv_from_tushare(ts_code, start_date, end_date)


if __name__ == "__main__":
    # 快速测试
    df = load_data("000001.SZ", "20240101", "20260327", source="db")
    print(f"加载 {len(df)} 根K线")
    print(df.tail(3))
