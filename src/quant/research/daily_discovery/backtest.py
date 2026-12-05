"""Swing backtest: signal at close T, enter open T+1."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np
import pandas as pd

from quant.research.daily_discovery.costs import cnc_round_trip_pct

Side = Literal["long", "short"]


@dataclass
class DailyTrade:
    symbol: str
    entry_date: object
    side: Side
    gross: float
    net: float
    hypothesis_id: str


def simulate_swing(
    g: pd.DataFrame,
    entry_i: int,
    side: Side,
    *,
    hold_days: int,
    stop_pct: float,
    target_pct: float | None,
) -> float:
    if entry_i >= len(g) - 1:
        return 0.0
    entry = float(g.iloc[entry_i + 1]["open"])
    last = min(entry_i + 1 + hold_days, len(g) - 1)
    exit_i = last
    if side == "long":
        stop = entry * (1 - stop_pct)
        target = entry * (1 + target_pct) if target_pct else None
    else:
        stop = entry * (1 + stop_pct)
        target = entry * (1 - target_pct) if target_pct else None

    for j in range(entry_i + 1, last + 1):
        row = g.iloc[j]
        hi, lo = float(row["high"]), float(row["low"])
        if side == "long":
            if lo <= stop:
                return (stop - entry) / entry
            if target is not None and hi >= target:
                return (target - entry) / entry
        else:
            if hi >= stop:
                return (entry - stop) / entry
            if target is not None and lo <= target:
                return (entry - target) / entry
        exit_i = j
    cl = float(g.iloc[exit_i]["close"])
    if side == "long":
        return (cl - entry) / entry
    return (entry - cl) / entry


def backtest_signals(
    g: pd.DataFrame,
    signal_idx: np.ndarray,
    side: Side,
    *,
    hypothesis_id: str,
    symbol: str,
    hold_days: int = 5,
    stop_pct: float = 0.04,
    target_pct: float | None = 0.06,
    slip_bps: float = 5.0,
    notional: float = 100_000.0,
) -> list[DailyTrade]:
    g = g.sort_values("date").reset_index(drop=True)
    cost = cnc_round_trip_pct(notional, slip_bps=slip_bps)
    trades: list[DailyTrade] = []
    cooldown = -1
    for i in signal_idx:
        i = int(i)
        if i <= cooldown or i >= len(g) - hold_days - 2:
            continue
        gross = simulate_swing(g, i, side, hold_days=hold_days, stop_pct=stop_pct, target_pct=target_pct)
        net = gross - cost
        trades.append(
            DailyTrade(symbol, g.iloc[i]["date"], side, gross, net, hypothesis_id)
        )
        cooldown = i + hold_days
    return trades