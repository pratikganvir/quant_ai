"""Simple RELIANCE 1-minute intraday templates for walk-forward validation (no month cherry-picking)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Literal

import pandas as pd

Side = Literal["long", "short"]
StrategyId = Literal[
    "orb_neutral",
    "orb_gap_aligned",
    "failed_or_break",
    "weak_morning_break",
]


@dataclass(frozen=True)
class TradeResult:
    session_date: date
    strategy: StrategyId
    side: Side
    gross: float  # decimal price return
    reason: str


def _simulate_from_bar(
    day: pd.DataFrame,
    start_idx: int,
    side: Side,
    entry: float,
    stop: float,
    target: float | None,
    flat_time,
) -> tuple[float, str]:
    for _, r in day.loc[start_idx:].iterrows():
        hi, lo, cl = float(r["high"]), float(r["low"]), float(r["close"])
        if side == "long":
            if lo <= stop:
                return (stop - entry) / entry, "stop"
            if target is not None and hi >= target:
                return (target - entry) / entry, "target"
        else:
            if hi >= stop:
                return (entry - stop) / entry, "stop"
            if target is not None and lo <= target:
                return (entry - target) / entry, "target"
        if r["datetime"].time() >= flat_time:
            if side == "long":
                return (cl - entry) / entry, "time"
            return (entry - cl) / entry, "time"
    cl = float(day.iloc[-1]["close"])
    if side == "long":
        return (cl - entry) / entry, "eod"
    return (entry - cl) / entry, "eod"


def _row_session_date(row: pd.Series) -> date:
    raw = row["session_date"]
    if isinstance(raw, date):
        return raw
    return pd.Timestamp(raw).date()


def _opening_range(day: pd.DataFrame, end_hm: tuple[int, int] = (9, 29)) -> tuple[float, float, float] | None:
    end = pd.Timestamp(f"{end_hm[0]:02d}:{end_hm[1]:02d}:00").time()
    or_bars = day[day["datetime"].dt.time <= end]
    if len(or_bars) < 10:
        return None
    o = float(or_bars.iloc[0]["open"])
    hi = float(or_bars["high"].max())
    lo = float(or_bars["low"].min())
    return o, hi, lo


def _prev_session_close(df: pd.DataFrame, session_date: date) -> float | None:
    prior = df.loc[df["session_date"] < session_date]
    if prior.empty:
        return None
    last_day = prior.groupby("session_date", sort=False).tail(1)
    if last_day.empty:
        return None
    return float(last_day.iloc[-1]["close"])


def run_orb_neutral(day: pd.DataFrame, *, stop_buffer_pct: float = 0.0) -> TradeResult | None:
    """First close outside 15m OR after 09:30 — stop opposite side of OR, exit 15:15."""
    orp = _opening_range(day)
    if orp is None:
        return None
    _, or_hi, or_lo = orp
    if or_hi <= or_lo:
        return None
    start_t = pd.Timestamp("09:30").time()
    last_entry = pd.Timestamp("14:00").time()
    flat_t = pd.Timestamp("15:15").time()
    for i, r in day.iterrows():
        t = r["datetime"].time()
        if t < start_t or t > last_entry:
            continue
        cl = float(r["close"])
        side: Side | None = None
        if cl > or_hi:
            side = "long"
            entry, stop = cl, or_lo * (1 - stop_buffer_pct)
        elif cl < or_lo:
            side = "short"
            entry, stop = cl, or_hi * (1 + stop_buffer_pct)
        else:
            continue
        if side == "long" and entry <= stop:
            continue
        if side == "short" and entry >= stop:
            continue
        gross, reason = _simulate_from_bar(day, i, side, entry, stop, None, flat_t)
        return TradeResult(_row_session_date(r), "orb_neutral", side, gross, reason)
    return None


def run_orb_gap_aligned(day: pd.DataFrame, prev_close: float | None) -> TradeResult | None:
    """ORB only when break direction matches overnight gap sign (small-gap filter)."""
    orp = _opening_range(day)
    if orp is None or prev_close is None or prev_close <= 0:
        return None
    o, or_hi, or_lo = orp
    gap = o / prev_close - 1
    if abs(gap) > 0.005:
        return None
    start_t = pd.Timestamp("09:30").time()
    last_entry = pd.Timestamp("14:00").time()
    flat_t = pd.Timestamp("15:15").time()
    for i, r in day.iterrows():
        t = r["datetime"].time()
        if t < start_t or t > last_entry:
            continue
        cl = float(r["close"])
        if gap > 0 and cl > or_hi:
            side: Side = "long"
            entry, stop = cl, or_lo
        elif gap < 0 and cl < or_lo:
            side = "short"
            entry, stop = cl, or_hi
        else:
            continue
        gross, reason = _simulate_from_bar(day, i, side, entry, stop, None, flat_t)
        return TradeResult(_row_session_date(r), "orb_gap_aligned", side, gross, reason)
    return None


def run_failed_or_break(day: pd.DataFrame) -> TradeResult | None:
    """Fade first OR breakout that fails back inside range (10:00–11:30)."""
    orp = _opening_range(day)
    if orp is None:
        return None
    _, or_hi, or_lo = orp
    mid = (or_hi + or_lo) / 2
    win_start = pd.Timestamp("10:00").time()
    win_end = pd.Timestamp("11:30").time()
    flat_t = pd.Timestamp("15:15").time()
    broke_up = broke_dn = False
    for i, r in day.iterrows():
        t = r["datetime"].time()
        if t < win_start:
            if float(r["high"]) > or_hi:
                broke_up = True
            if float(r["low"]) < or_lo:
                broke_dn = True
            continue
        if t > win_end:
            break
        cl = float(r["close"])
        if broke_up and or_lo <= cl <= or_hi:
            entry = cl
            stop = or_hi * 1.002
            target = mid
            gross, reason = _simulate_from_bar(day, i, "short", entry, stop, target, flat_t)
            return TradeResult(_row_session_date(r), "failed_or_break", "short", gross, reason)
        if broke_dn and or_lo <= cl <= or_hi:
            entry = cl
            stop = or_lo * 0.998
            target = mid
            gross, reason = _simulate_from_bar(day, i, "long", entry, stop, target, flat_t)
            return TradeResult(_row_session_date(r), "failed_or_break", "long", gross, reason)
    return None


def run_weak_morning_break(
    day: pd.DataFrame,
    *,
    morning_thresh: float = -0.002,
    stop_pct: float = 0.005,
    side_mode: Literal["short_only", "both"] = "short_only",
) -> TradeResult | None:
    """After weak/strong first 45m, trade first break of 09:15–09:59 range in bias direction."""
    day = day.sort_values("datetime")
    m45 = day[day["datetime"].dt.time <= pd.Timestamp("09:59").time()]
    if len(m45) < 30:
        return None
    morn_ret = float(m45.iloc[-1]["close"]) / float(m45.iloc[0]["open"]) - 1
    bias: Side | None = None
    if morn_ret <= morning_thresh:
        bias = "short"
    elif side_mode == "both" and morn_ret >= -morning_thresh:
        bias = "long"
    else:
        return None
    range_hi = float(m45["high"].max())
    range_lo = float(m45["low"].min())
    start_t = pd.Timestamp("10:00").time()
    last_entry = pd.Timestamp("13:30").time()
    flat_t = pd.Timestamp("15:15").time()
    for i, r in day.iterrows():
        t = r["datetime"].time()
        if t < start_t or t > last_entry:
            continue
        cl = float(r["close"])
        if bias == "short" and cl < range_lo:
            entry = cl
            stop = entry * (1 + stop_pct)
            gross, reason = _simulate_from_bar(day, i, "short", entry, stop, None, flat_t)
            return TradeResult(_row_session_date(r), "weak_morning_break", "short", gross, reason)
        if bias == "long" and cl > range_hi:
            entry = cl
            stop = entry * (1 - stop_pct)
            gross, reason = _simulate_from_bar(day, i, "long", entry, stop, None, flat_t)
            return TradeResult(_row_session_date(r), "weak_morning_break", "long", gross, reason)
    return None


def backtest_strategy(
    df: pd.DataFrame,
    strategy: StrategyId,
    date_start: date | None = None,
    date_end: date | None = None,
    **kwargs,
) -> list[TradeResult]:
    out: list[TradeResult] = []
    for session_date, day in df.groupby("session_date", sort=True):
        sd = session_date if isinstance(session_date, date) else pd.Timestamp(session_date).date()
        if date_start and sd < date_start:
            continue
        if date_end and sd > date_end:
            continue
        day = day.copy()
        day["session_date"] = sd
        tr: TradeResult | None = None
        if strategy == "orb_neutral":
            tr = run_orb_neutral(day, **kwargs)
        elif strategy == "orb_gap_aligned":
            prev = _prev_session_close(df, sd)
            tr = run_orb_gap_aligned(day, prev)
        elif strategy == "failed_or_break":
            tr = run_failed_or_break(day)
        elif strategy == "weak_morning_break":
            tr = run_weak_morning_break(day, **kwargs)
        if tr is not None:
            out.append(tr)
    return out