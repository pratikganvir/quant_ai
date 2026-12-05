"""32 OHLCV-derived hypotheses (no conventional indicator stacks)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Literal

import numpy as np
import pandas as pd

Side = Literal["long", "short"]


@dataclass(frozen=True)
class HypothesisSpec:
    id: str
    name: str
    story: str
    side: Side
    stop_pct: float
    target_pct: float | None
    max_bars: int
    signal_fn: Callable[[pd.DataFrame], np.ndarray]


def _mask_idx(m: pd.Series) -> np.ndarray:
    return np.flatnonzero(m.fillna(False).to_numpy())


def _between_minutes(g: pd.DataFrame, a: int, b: int) -> pd.Series:
    mod = g["minute_of_day"]
    return (mod >= a) & (mod <= b)


# --- Price structure ---
def h01_lower_wick_reversal(g: pd.DataFrame) -> np.ndarray:
    """Long lower wick rejection + close above mid-range."""
    mid = (g["high"] + g["low"]) / 2
    m = (g["lower_wick_pct"] > 0.55) & (g["close"] > mid) & (g["close"] > g["open"])
    return _mask_idx(m & _between_minutes(g, 9 * 60 + 20, 14 * 60 + 30))


def h02_upper_wick_fade(g: pd.DataFrame) -> np.ndarray:
    m = (g["upper_wick_pct"] > 0.55) & (g["close"] < g["open"])
    return _mask_idx(m & _between_minutes(g, 9 * 60 + 20, 14 * 60 + 30))


def h03_compression_break_long(g: pd.DataFrame) -> np.ndarray:
    prev_c = range_compress = g["range_compress"].shift(1)
    m = (prev_c < 0.6) & (g["close"] > g["high"].shift(1)) & (g["vol_z"] > 1.2)
    return _mask_idx(m & _between_minutes(g, 10 * 60, 14 * 60))


def h04_compression_break_short(g: pd.DataFrame) -> np.ndarray:
    prev_c = g["range_compress"].shift(1)
    m = (prev_c < 0.6) & (g["close"] < g["low"].shift(1)) & (g["vol_z"] > 1.2)
    return _mask_idx(m & _between_minutes(g, 10 * 60, 14 * 60))


def h05_three_bar_momentum(g: pd.DataFrame) -> np.ndarray:
    up = (g["close"] > g["open"]).rolling(3).sum() == 3
    m = up & (g["mom_5"] > 0.002) & (g["range_pct"] > g["range_pct"].rolling(30).median())
    return _mask_idx(m & _between_minutes(g, 9 * 60 + 45, 14 * 60))


def h06_three_bar_exhaustion_short(g: pd.DataFrame) -> np.ndarray:
    up = (g["close"] > g["open"]).rolling(3).sum() == 3
    m = up & (g["vol_z"] < -0.3) & (g["upper_wick_pct"] > 0.4)
    return _mask_idx(m & _between_minutes(g, 10 * 60, 14 * 60))


def h07_failed_high_vwap_short(g: pd.DataFrame) -> np.ndarray:
    touch = g["high"] > g["vwap"] * 1.001
    fail = touch.shift(1) & (g["close"] < g["vwap"]) & (g["close"] < g["open"])
    return _mask_idx(fail & _between_minutes(g, 10 * 60, 14 * 60 + 30))


def h08_failed_low_vwap_long(g: pd.DataFrame) -> np.ndarray:
    touch = g["low"] < g["vwap"] * 0.999
    fail = touch.shift(1) & (g["close"] > g["vwap"]) & (g["close"] > g["open"])
    return _mask_idx(fail & _between_minutes(g, 10 * 60, 14 * 60 + 30))


# --- Volume ---
def h09_vol_spike_small_body_fade_short(g: pd.DataFrame) -> np.ndarray:
    m = (g["vol_z"] > 2.0) & (g["body_pct"] < 0.35) & (g["close"] > g["open"])
    return _mask_idx(m & _between_minutes(g, 10 * 60, 14 * 60))


def h10_vol_spike_small_body_fade_long(g: pd.DataFrame) -> np.ndarray:
    m = (g["vol_z"] > 2.0) & (g["body_pct"] < 0.35) & (g["close"] < g["open"])
    return _mask_idx(m & _between_minutes(g, 10 * 60, 14 * 60))


def h11_vol_dry_break_short(g: pd.DataFrame) -> np.ndarray:
    m = (g["vol_z"] < -0.5) & (g["close"] < g["low"].shift(2))
    return _mask_idx(m & _between_minutes(g, 10 * 60, 14 * 60))


def h12_vol_confirm_break_long(g: pd.DataFrame) -> np.ndarray:
    m = (g["vol_z"] > 1.0) & (g["close"] > g["high"].shift(1)) & (g["vwap_dev"] > 0)
    return _mask_idx(m & _between_minutes(g, 10 * 60, 14 * 60))


# --- Microstructure proxies ---
def h13_neg_autocorr_fade_long(g: pd.DataFrame) -> np.ndarray:
    r, r1 = g["ret_1m"], g["ret_1m"].shift(1)
    cov = (r * r1).rolling(15, min_periods=10).mean() - r.rolling(15).mean() * r1.rolling(15).mean()
    m = (cov < 0) & (g["ret_1m"] < -0.0015)
    return _mask_idx(m & _between_minutes(g, 10 * 60, 14 * 60))


def h14_pos_autocorr_mom_long(g: pd.DataFrame) -> np.ndarray:
    r, r1 = g["ret_1m"], g["ret_1m"].shift(1)
    cov = (r * r1).rolling(15, min_periods=10).mean() - r.rolling(15).mean() * r1.rolling(15).mean()
    m = (cov > 0) & (g["ret_1m"] > 0.001) & (g["close"] > g["vwap"])
    return _mask_idx(m & _between_minutes(g, 10 * 60, 14 * 60))


def h15_vol_cluster_break(g: pd.DataFrame) -> np.ndarray:
    vr = g["range_pct"].rolling(20).mean()
    m = (g["range_pct"] > 1.8 * vr) & (g["close"] > g["open"])
    return _mask_idx(m & _between_minutes(g, 9 * 60 + 45, 14 * 60))


def h16_absorption_long(g: pd.DataFrame) -> np.ndarray:
    m = (g["lower_wick_pct"] > 0.5) & (g["vol_z"] > 1.5) & (g["close"] > g["open"])
    return _mask_idx(m & _between_minutes(g, 10 * 60, 14 * 60))


# --- Time ---
def h17_opening_drive_long(g: pd.DataFrame) -> np.ndarray:
    or_end = 9 * 60 + 44
    m = _between_minutes(g, 9 * 60 + 45, 10 * 60 + 30)
    morning = g["minute_of_day"] <= or_end
    if morning.any():
        or_hi = g.loc[morning, "high"].max()
        return _mask_idx(m & (g["close"] > or_hi) & (g["close"].shift(1) <= or_hi))
    return np.array([], dtype=int)


def h18_opening_drive_short(g: pd.DataFrame) -> np.ndarray:
    or_end = 9 * 60 + 44
    m = _between_minutes(g, 9 * 60 + 45, 10 * 60 + 30)
    morning = g["minute_of_day"] <= or_end
    if morning.any():
        or_lo = g.loc[morning, "low"].min()
        return _mask_idx(m & (g["close"] < or_lo) & (g["close"].shift(1) >= or_lo))
    return np.array([], dtype=int)


def h19_lunch_fade_vwap_long(g: pd.DataFrame) -> np.ndarray:
    m = _between_minutes(g, 12 * 60, 13 * 60 + 30) & (g["vwap_dev"] < -0.003)
    return _mask_idx(m)


def h20_lunch_fade_vwap_short(g: pd.DataFrame) -> np.ndarray:
    m = _between_minutes(g, 12 * 60, 13 * 60 + 30) & (g["vwap_dev"] > 0.003)
    return _mask_idx(m)


def h21_power_hour_mom_long(g: pd.DataFrame) -> np.ndarray:
    m = _between_minutes(g, 14 * 60 + 30, 15 * 60 + 15) & (g["close"] > g["vwap"]) & (g["mom_15"] > 0.002)
    return _mask_idx(m)


def h22_power_hour_fade_short(g: pd.DataFrame) -> np.ndarray:
    m = _between_minutes(g, 14 * 60 + 30, 15 * 60 + 15) & (g["vwap_dev"] > 0.004) & (g["upper_wick_pct"] > 0.45)
    return _mask_idx(m)


def h23_monday_weak_open_short(g: pd.DataFrame) -> np.ndarray:
    wd = pd.to_datetime(g["session_date"]).dt.weekday
    if len(g) == 0 or wd.iloc[0] != 0:
        return np.array([], dtype=int)
    open_px = float(g.iloc[0]["open"])
    m945 = g["minute_of_day"] <= 9 * 60 + 44
    if not m945.any():
        return np.array([], dtype=int)
    weak = float(g.loc[m945, "close"].iloc[-1]) / open_px - 1 <= -0.002
    if not weak:
        return np.array([], dtype=int)
    lo = float(g.loc[m945, "low"].min())
    m = _between_minutes(g, 9 * 60 + 45, 10 * 60 + 30) & (g["close"] < lo)
    return _mask_idx(m)


def h24_friday_close_long(g: pd.DataFrame) -> np.ndarray:
    wd = pd.to_datetime(g["session_date"]).dt.weekday
    m = (wd == 4) & _between_minutes(g, 14 * 60 + 45, 15 * 60 + 15) & (g["close"] > g["vwap"])
    return _mask_idx(m)


# --- VWAP / range ---
def h25_vwap_band_long(g: pd.DataFrame) -> np.ndarray:
    m = (g["vwap_dev"] < -0.004) & (g["lower_wick_pct"] > 0.4)
    return _mask_idx(m & _between_minutes(g, 10 * 60, 14 * 60))


def h26_vwap_band_short(g: pd.DataFrame) -> np.ndarray:
    m = (g["vwap_dev"] > 0.004) & (g["upper_wick_pct"] > 0.4)
    return _mask_idx(m & _between_minutes(g, 10 * 60, 14 * 60))


def h27_or_failure_short(g: pd.DataFrame) -> np.ndarray:
    or_mask = g["minute_of_day"] <= 9 * 60 + 29
    if not or_mask.any():
        return np.array([], dtype=int)
    or_hi = g.loc[or_mask, "high"].max()
    broke = (g["high"] > or_hi).cummax()
    m = broke & (g["close"] < or_hi) & _between_minutes(g, 10 * 60, 11 * 60 + 30)
    return _mask_idx(m)


def h28_or_failure_long(g: pd.DataFrame) -> np.ndarray:
    or_mask = g["minute_of_day"] <= 9 * 60 + 29
    if not or_mask.any():
        return np.array([], dtype=int)
    or_lo = g.loc[or_mask, "low"].min()
    broke = (g["low"] < or_lo).cummin()
    m = broke & (g["close"] > or_lo) & _between_minutes(g, 10 * 60, 11 * 60 + 30)
    return _mask_idx(m)


def h29_accel_decel_short(g: pd.DataFrame) -> np.ndarray:
    m = (g["mom_5"] > 0.003) & (g["mom_15"] < g["mom_5"]) & (g["upper_wick_pct"] > 0.35)
    return _mask_idx(m & _between_minutes(g, 10 * 60, 14 * 60))


def h30_accel_decel_long(g: pd.DataFrame) -> np.ndarray:
    m = (g["mom_5"] < -0.003) & (g["mom_15"] > g["mom_5"]) & (g["lower_wick_pct"] > 0.35)
    return _mask_idx(m & _between_minutes(g, 10 * 60, 14 * 60))


def h31_inside_bar_break_long(g: pd.DataFrame) -> np.ndarray:
    inside = (g["high"] <= g["high"].shift(1)) & (g["low"] >= g["low"].shift(1))
    m = inside.shift(1) & (g["close"] > g["high"].shift(1))
    return _mask_idx(m & _between_minutes(g, 10 * 60, 14 * 60))


def h32_inside_bar_break_short(g: pd.DataFrame) -> np.ndarray:
    inside = (g["high"] <= g["high"].shift(1)) & (g["low"] >= g["low"].shift(1))
    m = inside.shift(1) & (g["close"] < g["low"].shift(1))
    return _mask_idx(m & _between_minutes(g, 10 * 60, 14 * 60))


HYPOTHESES: list[HypothesisSpec] = [
    HypothesisSpec("H01", "Lower wick rejection", "Sell-side exhaustion", "long", 0.003, 0.004, 15, h01_lower_wick_reversal),
    HypothesisSpec("H02", "Upper wick fade", "Buy-side rejection", "short", 0.003, 0.004, 15, h02_upper_wick_fade),
    HypothesisSpec("H03", "Compression break up", "Stored energy release", "long", 0.0035, 0.005, 20, h03_compression_break_long),
    HypothesisSpec("H04", "Compression break down", "Stored energy release", "short", 0.0035, 0.005, 20, h04_compression_break_short),
    HypothesisSpec("H05", "3-bar momentum", "Short persistence", "long", 0.003, 0.004, 12, h05_three_bar_momentum),
    HypothesisSpec("H06", "3-bar exhaustion", "Climactic buy", "short", 0.003, 0.004, 12, h06_three_bar_exhaustion_short),
    HypothesisSpec("H07", "Failed VWAP reclaim short", "Failed auction", "short", 0.003, 0.004, 15, h07_failed_high_vwap_short),
    HypothesisSpec("H08", "Failed VWAP lose long", "Failed sell auction", "long", 0.003, 0.004, 15, h08_failed_low_vwap_long),
    HypothesisSpec("H09", "Vol spike fade short", "Absorption", "short", 0.003, 0.003, 10, h09_vol_spike_small_body_fade_short),
    HypothesisSpec("H10", "Vol spike fade long", "Absorption", "long", 0.003, 0.003, 10, h10_vol_spike_small_body_fade_long),
    HypothesisSpec("H11", "Low vol break short", "Thin book slip", "short", 0.003, 0.004, 15, h11_vol_dry_break_short),
    HypothesisSpec("H12", "Vol confirm break long", "Informed flow", "long", 0.003, 0.005, 15, h12_vol_confirm_break_long),
    HypothesisSpec("H13", "Neg autocorr dip long", "Mean reversion", "long", 0.003, 0.003, 10, h13_neg_autocorr_fade_long),
    HypothesisSpec("H14", "Pos autocorr mom long", "Micro momentum", "long", 0.003, 0.004, 12, h14_pos_autocorr_mom_long),
    HypothesisSpec("H15", "Vol cluster thrust", "Burst continuation", "long", 0.004, 0.005, 15, h15_vol_cluster_break),
    HypothesisSpec("H16", "Volume absorption long", "Support", "long", 0.003, 0.004, 15, h16_absorption_long),
    HypothesisSpec("H17", "Open drive long", "OR break", "long", 0.0035, None, 30, h17_opening_drive_long),
    HypothesisSpec("H18", "Open drive short", "OR break", "short", 0.0035, None, 30, h18_opening_drive_short),
    HypothesisSpec("H19", "Lunch VWAP long", "Midday MR", "long", 0.0025, 0.003, 20, h19_lunch_fade_vwap_long),
    HypothesisSpec("H20", "Lunch VWAP short", "Midday MR", "short", 0.0025, 0.003, 20, h20_lunch_fade_vwap_short),
    HypothesisSpec("H21", "Power hour long", "Close pressure", "long", 0.003, 0.003, 8, h21_power_hour_mom_long),
    HypothesisSpec("H22", "Power hour fade short", "Late stretch", "short", 0.003, 0.003, 8, h22_power_hour_fade_short),
    HypothesisSpec("H23", "Monday weak open short", "Weekend mean rev", "short", 0.004, 0.004, 20, h23_monday_weak_open_short),
    HypothesisSpec("H24", "Friday close long", "Positioning", "long", 0.003, 0.003, 10, h24_friday_close_long),
    HypothesisSpec("H25", "VWAP band long", "Institutional anchor", "long", 0.003, 0.003, 15, h25_vwap_band_long),
    HypothesisSpec("H26", "VWAP band short", "Institutional anchor", "short", 0.003, 0.003, 15, h26_vwap_band_short),
    HypothesisSpec("H27", "OR failure short", "Trapped longs", "short", 0.003, 0.004, 15, h27_or_failure_short),
    HypothesisSpec("H28", "OR failure long", "Trapped shorts", "long", 0.003, 0.004, 15, h28_or_failure_long),
    HypothesisSpec("H29", "Momentum decel short", "Blow-off", "short", 0.003, 0.004, 12, h29_accel_decel_short),
    HypothesisSpec("H30", "Sell decel long", "Selling exhaustion", "long", 0.003, 0.004, 12, h30_accel_decel_long),
    HypothesisSpec("H31", "Inside bar long", "Coil break", "long", 0.003, 0.004, 15, h31_inside_bar_break_long),
    HypothesisSpec("H32", "Inside bar short", "Coil break", "short", 0.003, 0.004, 15, h32_inside_bar_break_short),
]