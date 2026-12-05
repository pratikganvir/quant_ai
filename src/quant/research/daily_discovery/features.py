"""Daily bar features (no lookahead on signal day)."""

from __future__ import annotations

import numpy as np
import pandas as pd


def enrich_daily(g: pd.DataFrame) -> pd.DataFrame:
    g = g.sort_values("date").copy()
    o, h, l, c, v = g["open"], g["high"], g["low"], g["close"], g["volume"]
    rng = (h - l).replace(0, np.nan)
    g["ret_1d"] = c.pct_change()
    g["gap"] = o / c.shift(1) - 1
    g["body_pct"] = (c - o).abs() / rng
    g["upper_wick"] = (h - np.maximum(o, c)) / rng
    g["lower_wick"] = (np.minimum(o, c) - l) / rng
    g["range_pct"] = rng / c
    g["vol_ma20"] = v.rolling(20, min_periods=10).mean()
    g["vol_ratio"] = v / g["vol_ma20"].replace(0, np.nan)
    g["sma20"] = c.rolling(20, min_periods=20).mean()
    g["sma50"] = c.rolling(50, min_periods=50).mean()
    g["sma200"] = c.rolling(200, min_periods=200).mean()
    g["high_20"] = h.rolling(20, min_periods=20).max()
    g["low_20"] = l.rolling(20, min_periods=20).min()
    g["high_52w"] = h.rolling(252, min_periods=126).max()
    g["low_52w"] = l.rolling(252, min_periods=126).min()
    atr = (h - l).rolling(14, min_periods=14).mean()
    g["atr"] = atr
    g["atr_pct"] = atr / c
    g["range_5d"] = rng.rolling(5, min_periods=5).mean()
    g["nr7"] = rng <= rng.rolling(7, min_periods=7).min()
    g["fwd_ret_5d"] = c.shift(-5) / c - 1
    g["fwd_ret_10d"] = c.shift(-10) / c - 1
    return g


def enrich_panel(df: pd.DataFrame) -> pd.DataFrame:
    return pd.concat([enrich_daily(g) for _, g in df.groupby("symbol", sort=False)], ignore_index=True)