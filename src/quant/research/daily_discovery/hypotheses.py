"""Daily hypotheses from price/volume/time structure (no fixed-indicator stacks)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Literal

import numpy as np
import pandas as pd

Side = Literal["long", "short"]


@dataclass(frozen=True)
class DailyHypothesis:
    id: str
    name: str
    side: Side
    hold_days: int
    stop_pct: float
    target_pct: float | None
    signal_fn: Callable[[pd.DataFrame, dict[str, pd.Series] | None], np.ndarray]


def _idx(m: pd.Series) -> np.ndarray:
    return np.flatnonzero(m.fillna(False).to_numpy())


# Regime: NIFTYBEES close > SMA200 (optional merge)
def _regime_bull(regime: dict[str, pd.Series] | None) -> pd.Series | None:
    if regime is None:
        return None
    return regime.get("bull")


def h01_gap_down_mr(g: pd.DataFrame, regime: dict | None) -> np.ndarray:
    m = g["gap"] <= -0.015
    r = _regime_bull(regime)
    if r is not None:
        m &= r.reindex(g.index, fill_value=False).to_numpy()
    return _idx(pd.Series(m, index=g.index))


def h02_gap_up_fade(g: pd.DataFrame, regime: dict | None) -> np.ndarray:
    return _idx(g["gap"] >= 0.015)


def h03_nr7_break_long(g: pd.DataFrame, regime: dict | None) -> np.ndarray:
    prev_nr = g["nr7"].shift(1)
    m = prev_nr & (g["close"] > g["high_20"].shift(1))
    return _idx(m)


def h04_nr7_break_short(g: pd.DataFrame, regime: dict | None) -> np.ndarray:
    prev_nr = g["nr7"].shift(1)
    m = prev_nr & (g["close"] < g["low_20"].shift(1))
    return _idx(m)


def h05_20d_high_break_long(g: pd.DataFrame, regime: dict | None) -> np.ndarray:
    return _idx(g["close"] > g["high_20"].shift(1))


def h06_20d_low_break_short(g: pd.DataFrame, regime: dict | None) -> np.ndarray:
    return _idx(g["close"] < g["low_20"].shift(1))


def h07_vol_capitulation_long(g: pd.DataFrame, regime: dict | None) -> np.ndarray:
    m = (g["vol_ratio"] > 2.0) & (g["close"] < g["open"]) & (g["ret_1d"] < -0.02)
    return _idx(m)


def h08_vol_climax_short(g: pd.DataFrame, regime: dict | None) -> np.ndarray:
    m = (g["vol_ratio"] > 2.0) & (g["close"] > g["open"]) & (g["ret_1d"] > 0.02)
    return _idx(m)


def h09_three_down_long(g: pd.DataFrame, regime: dict | None) -> np.ndarray:
    m = (g["ret_1d"] < 0).rolling(3).sum() == 3
    return _idx(m)


def h10_three_up_short(g: pd.DataFrame, regime: dict | None) -> np.ndarray:
    m = (g["ret_1d"] > 0).rolling(3).sum() == 3
    return _idx(m)


def h11_strong_close_long(g: pd.DataFrame, regime: dict | None) -> np.ndarray:
    loc = (g["close"] - g["low"]) / (g["high"] - g["low"]).replace(0, np.nan)
    m = (loc > 0.75) & (g["close"] > g["sma50"])
    return _idx(m)


def h12_weak_close_short(g: pd.DataFrame, regime: dict | None) -> np.ndarray:
    loc = (g["close"] - g["low"]) / (g["high"] - g["low"]).replace(0, np.nan)
    m = (loc < 0.25) & (g["close"] < g["sma50"])
    return _idx(m)


def h13_pullback_sma20_long(g: pd.DataFrame, regime: dict | None) -> np.ndarray:
    m = (g["sma50"] > g["sma200"]) & (g["low"] <= g["sma20"]) & (g["close"] > g["sma20"])
    return _idx(m)


def h14_near_52w_high_long(g: pd.DataFrame, regime: dict | None) -> np.ndarray:
    m = g["close"] >= g["high_52w"] * 0.98
    return _idx(m)


def h15_failed_20d_high_short(g: pd.DataFrame, regime: dict | None) -> np.ndarray:
    touch = g["high"] >= g["high_20"]
    fail = touch.shift(1) & (g["close"] < g["high_20"].shift(1))
    return _idx(fail)


def h16_inside_day_break_long(g: pd.DataFrame, regime: dict | None) -> np.ndarray:
    inside = (g["high"] <= g["high"].shift(1)) & (g["low"] >= g["low"].shift(1))
    m = inside.shift(1) & (g["close"] > g["high"].shift(1))
    return _idx(m)


def h17_inside_day_break_short(g: pd.DataFrame, regime: dict | None) -> np.ndarray:
    inside = (g["high"] <= g["high"].shift(1)) & (g["low"] >= g["low"].shift(1))
    m = inside.shift(1) & (g["close"] < g["low"].shift(1))
    return _idx(m)


def h18_big_move_reversal_long(g: pd.DataFrame, regime: dict | None) -> np.ndarray:
    return _idx(g["ret_1d"] <= -0.04)


def h19_big_move_reversal_short(g: pd.DataFrame, regime: dict | None) -> np.ndarray:
    return _idx(g["ret_1d"] >= 0.04)


def h20_vol_trend_long(g: pd.DataFrame, regime: dict | None) -> np.ndarray:
    m = (g["vol_ratio"] > 1.5) & (g["close"] > g["open"]) & (g["close"] > g["sma20"])
    return _idx(m)


def h21_atr_contraction_break(g: pd.DataFrame, regime: dict | None) -> np.ndarray:
    tight = g["atr_pct"] < g["atr_pct"].rolling(20, min_periods=20).quantile(0.2)
    m = tight.shift(1) & (g["range_pct"] > g["range_pct"].shift(1) * 1.8) & (g["close"] > g["open"])
    return _idx(m)


def h22_monday_long_after_down_week(g: pd.DataFrame, regime: dict | None) -> np.ndarray:
    wd = pd.to_datetime(g["date"]).dt.weekday
    wk = g["close"].pct_change(5).shift(1)
    m = (wd == 0) & (wk < -0.02)
    return _idx(m)


def h23_regime_trend_long(g: pd.DataFrame, regime: dict | None) -> np.ndarray:
    r = _regime_bull(regime)
    if r is None:
        return np.array([], dtype=int)
    m = r & (g["close"] > g["sma20"]) & (g["sma20"] > g["sma50"])
    return _idx(pd.Series(m, index=g.index))


def h24_sma200_bounce_long(g: pd.DataFrame, regime: dict | None) -> np.ndarray:
    m = (g["low"] <= g["sma200"]) & (g["close"] > g["sma200"])
    return _idx(m)


def h25_range_expansion_mom_short(g: pd.DataFrame, regime: dict | None) -> np.ndarray:
    m = (g["range_pct"] > g["range_5d"] * 2) & (g["close"] < g["open"])
    return _idx(m)


def h26_low_vol_drifting_short(g: pd.DataFrame, regime: dict | None) -> np.ndarray:
    m = (g["vol_ratio"] < 0.6) & (g["close"] < g["sma20"]) & (g["sma20"] < g["sma50"])
    return _idx(m)


def h27_high_vol_gap_follow_long(g: pd.DataFrame, regime: dict | None) -> np.ndarray:
    m = (g["gap"] > 0.01) & (g["vol_ratio"] > 1.2) & (g["close"] > g["open"])
    return _idx(m)


def h28_wick_rejection_long(g: pd.DataFrame, regime: dict | None) -> np.ndarray:
    m = (g["lower_wick"] > 0.5) & (g["close"] > g["open"])
    return _idx(m)


def h29_wick_rejection_short(g: pd.DataFrame, regime: dict | None) -> np.ndarray:
    m = (g["upper_wick"] > 0.5) & (g["close"] < g["open"])
    return _idx(m)


def h30_donchian55_long(g: pd.DataFrame, regime: dict | None) -> np.ndarray:
    hi55 = g["high"].rolling(55, min_periods=55).max()
    m = g["close"] > hi55.shift(1)
    return _idx(m)


DAILY_HYPOTHESES: list[DailyHypothesis] = [
    DailyHypothesis("D01", "Gap down MR (regime)", "long", 5, 0.04, 0.06, h01_gap_down_mr),
    DailyHypothesis("D02", "Gap up fade", "short", 5, 0.04, 0.06, h02_gap_up_fade),
    DailyHypothesis("D03", "NR7 break up", "long", 10, 0.05, 0.10, h03_nr7_break_long),
    DailyHypothesis("D04", "NR7 break down", "short", 10, 0.05, 0.10, h04_nr7_break_short),
    DailyHypothesis("D05", "20d high break", "long", 10, 0.05, 0.12, h05_20d_high_break_long),
    DailyHypothesis("D06", "20d low break", "short", 10, 0.05, 0.12, h06_20d_low_break_short),
    DailyHypothesis("D07", "Vol capitulation", "long", 5, 0.05, 0.08, h07_vol_capitulation_long),
    DailyHypothesis("D08", "Vol climax short", "short", 5, 0.05, 0.08, h08_vol_climax_short),
    DailyHypothesis("D09", "3 down days", "long", 5, 0.04, 0.06, h09_three_down_long),
    DailyHypothesis("D10", "3 up days", "short", 5, 0.04, 0.06, h10_three_up_short),
    DailyHypothesis("D11", "Strong close", "long", 7, 0.04, 0.08, h11_strong_close_long),
    DailyHypothesis("D12", "Weak close", "short", 7, 0.04, 0.08, h12_weak_close_short),
    DailyHypothesis("D13", "SMA20 pullback", "long", 10, 0.05, 0.10, h13_pullback_sma20_long),
    DailyHypothesis("D14", "Near 52w high", "long", 15, 0.06, 0.12, h14_near_52w_high_long),
    DailyHypothesis("D15", "Failed 20d high", "short", 7, 0.05, 0.08, h15_failed_20d_high_short),
    DailyHypothesis("D16", "Inside break up", "long", 8, 0.04, 0.08, h16_inside_day_break_long),
    DailyHypothesis("D17", "Inside break down", "short", 8, 0.04, 0.08, h17_inside_day_break_short),
    DailyHypothesis("D18", "Big down reversal", "long", 5, 0.05, 0.08, h18_big_move_reversal_long),
    DailyHypothesis("D19", "Big up reversal", "short", 5, 0.05, 0.08, h19_big_move_reversal_short),
    DailyHypothesis("D20", "Vol trend long", "long", 8, 0.05, 0.10, h20_vol_trend_long),
    DailyHypothesis("D21", "ATR contraction break", "long", 10, 0.05, 0.10, h21_atr_contraction_break),
    DailyHypothesis("D22", "Monday after down week", "long", 5, 0.04, 0.06, h22_monday_long_after_down_week),
    DailyHypothesis("D23", "Regime trend long", "long", 10, 0.05, 0.10, h23_regime_trend_long),
    DailyHypothesis("D24", "SMA200 bounce", "long", 10, 0.05, 0.08, h24_sma200_bounce_long),
    DailyHypothesis("D25", "Range expansion down", "short", 5, 0.05, 0.08, h25_range_expansion_mom_short),
    DailyHypothesis("D26", "Low vol drift short", "short", 10, 0.05, 0.08, h26_low_vol_drifting_short),
    DailyHypothesis("D27", "Gap vol follow", "long", 7, 0.05, 0.10, h27_high_vol_gap_follow_long),
    DailyHypothesis("D28", "Lower wick long", "long", 5, 0.04, 0.06, h28_wick_rejection_long),
    DailyHypothesis("D29", "Upper wick short", "short", 5, 0.04, 0.06, h29_wick_rejection_short),
    DailyHypothesis("D30", "Donchian 55 long", "long", 15, 0.06, 0.15, h30_donchian55_long),
]