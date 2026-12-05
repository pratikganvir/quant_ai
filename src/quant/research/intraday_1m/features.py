"""Session-local microstructure features from OHLCV only (no lookahead)."""

from __future__ import annotations

import numpy as np
import pandas as pd


def enrich_bars(df: pd.DataFrame) -> pd.DataFrame:
    """Add features per symbol-session."""
    pieces: list[pd.DataFrame] = []

    for (sym, _sd), g in df.groupby(["symbol", "session_date"], sort=False):
        g = g.sort_values("datetime").copy()
        o, h, l, c, v = g["open"], g["high"], g["low"], g["close"], g["volume"]
        rng = (h - l).replace(0, np.nan)
        body = (c - o).abs()
        g["range_pct"] = rng / c
        g["body_pct"] = body / rng
        g["upper_wick_pct"] = (h - np.maximum(o, c)) / rng
        g["lower_wick_pct"] = (np.minimum(o, c) - l) / rng
        g["ret_1m"] = c.pct_change()
        tp = (h + l + c) / 3
        g["_pv"] = tp * v
        g["vwap"] = g["_pv"].cumsum() / v.cumsum().replace(0, np.nan)
        g["vwap_dev"] = (c - g["vwap"]) / g["vwap"]
        vol_ma = v.rolling(30, min_periods=10).mean()
        g["vol_z"] = (v - vol_ma) / vol_ma.replace(0, np.nan)
        rma = rng.rolling(20, min_periods=10).mean()
        g["range_compress"] = rng / rma.replace(0, np.nan)
        g["mom_5"] = c.pct_change(5)
        g["mom_15"] = c.pct_change(15)
        # Forward labels (for research; drop before live signal)
        g["fwd_ret_5"] = c.shift(-5) / c - 1
        g["fwd_ret_10"] = c.shift(-10) / c - 1
        g["fwd_ret_15"] = c.shift(-15) / c - 1
        g = g.drop(columns="_pv")
        pieces.append(g)

    return pd.concat(pieces, ignore_index=True)