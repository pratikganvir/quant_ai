"""Conservative intraday backtest: signal at close t, enter open t+1."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import time
from typing import Literal

import numpy as np
import pandas as pd

from quant.research.intraday_1m.costs import round_trip_cost_pct

Side = Literal["long", "short"]
FLAT = time(15, 20)
NO_ENTRY_AFTER = time(14, 45)


@dataclass
class Trade:
    symbol: str
    session_date: object
    hypothesis_id: str
    side: Side
    gross: float
    net: float


def simulate_trade(
    day: pd.DataFrame,
    entry_i: int,
    side: Side,
    stop_pct: float,
    target_pct: float | None,
    max_bars: int,
) -> tuple[float, int]:
    if entry_i >= len(day) - 1:
        return 0.0, entry_i
    entry = float(day.iloc[entry_i + 1]["open"])
    if side == "long":
        stop = entry * (1 - stop_pct)
        target = entry * (1 + target_pct) if target_pct else None
    else:
        stop = entry * (1 + stop_pct)
        target = entry * (1 - target_pct) if target_pct else None

    last_i = min(entry_i + 1 + max_bars, len(day) - 1)
    exit_px = entry
    for j in range(entry_i + 1, last_i + 1):
        r = day.iloc[j]
        hi, lo = float(r["high"]), float(r["low"])
        if side == "long":
            hit_stop = lo <= stop
            hit_tgt = target is not None and hi >= target
        else:
            hit_stop = hi >= stop
            hit_tgt = target is not None and lo <= target
        if hit_stop and hit_tgt:
            # conservative: stop first
            exit_px = stop
            return (exit_px - entry) / entry if side == "long" else (entry - exit_px) / entry, j
        if hit_stop:
            exit_px = stop
            return (exit_px - entry) / entry if side == "long" else (entry - exit_px) / entry, j
        if hit_tgt:
            exit_px = target
            return (exit_px - entry) / entry if side == "long" else (entry - exit_px) / entry, j
        if r["datetime"].time() >= FLAT:
            exit_px = float(r["close"])
            break
        exit_px = float(r["close"])
    if side == "long":
        return (exit_px - entry) / entry, last_i
    return (entry - exit_px) / entry, last_i


def backtest_signals(
    day: pd.DataFrame,
    signal_idx: np.ndarray,
    side: Side,
    *,
    hypothesis_id: str,
    symbol: str,
    stop_pct: float = 0.003,
    target_pct: float | None = 0.004,
    max_bars: int = 15,
    max_trades_per_day: int = 3,
    leverage: float = 4.0,
    slip_bps: float = 3.0,
) -> list[Trade]:
    day = day.sort_values("datetime").reset_index(drop=True)
    cost = round_trip_cost_pct(100_000 * leverage, slip_bps=slip_bps)
    trades: list[Trade] = []
    cooldown_until = -1
    for i in signal_idx:
        i = int(i)
        if len(trades) >= max_trades_per_day:
            break
        if i <= cooldown_until or i >= len(day) - 2:
            continue
        t = day.iloc[i]["datetime"].time()
        if t >= NO_ENTRY_AFTER or t < time(9, 20):
            continue
        gross, exit_j = simulate_trade(day, i, side, stop_pct, target_pct, max_bars)
        net = gross * leverage - cost
        sd = day.iloc[i]["session_date"]
        trades.append(Trade(symbol, sd, hypothesis_id, side, gross, net))
        cooldown_until = exit_j + 2
    return trades