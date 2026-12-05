"""Chartink / Kivanc Supertrend.

Parameter order is period, then multiplier. ``supertrend(3, 1)`` is a 3-bar
Average True Range and a band one ATR away from the bar midpoint. The ATR is
Wilder's average: a simple average of the first ``period`` true ranges, then

    ATR_t = (ATR_{t-1} * (period - 1) + TR_t) / period

The line sits under price in an uptrend and over price in a downtrend. It
ratchets with the trend and flips only when the close crosses the previous
bar's opposite band.
"""

from __future__ import annotations

import numpy as np


def wilder_atr(high: np.ndarray, low: np.ndarray, close: np.ndarray, period: int) -> np.ndarray:
    """Wilder ATR. NaN until ``period`` true ranges exist."""
    n = len(close)
    atr = np.full(n, np.nan, dtype=float)
    if period < 1 or n < period:
        return atr
    high = np.asarray(high, dtype=float)
    low = np.asarray(low, dtype=float)
    close = np.asarray(close, dtype=float)
    tr = np.empty(n, dtype=float)
    tr[0] = high[0] - low[0]
    for i in range(1, n):
        tr[i] = max(high[i] - low[i], abs(high[i] - close[i - 1]), abs(low[i] - close[i - 1]))
    atr[period - 1] = float(np.mean(tr[:period]))
    for i in range(period, n):
        atr[i] = (atr[i - 1] * (period - 1) + tr[i]) / period
    return atr


def supertrend(
    high: np.ndarray,
    low: np.ndarray,
    close: np.ndarray,
    period: int = 3,
    multiplier: float = 1.0,
) -> tuple[np.ndarray, np.ndarray]:
    """Plotted Supertrend line and trend.

    Trend is ``+1`` when the line is the lower band and ``-1`` when it is the
    upper band. Bars before the ATR exists are NaN and trend ``0``.
    """
    high = np.asarray(high, dtype=float)
    low = np.asarray(low, dtype=float)
    close = np.asarray(close, dtype=float)
    n = len(close)
    line = np.full(n, np.nan, dtype=float)
    trend = np.zeros(n, dtype=int)
    atr = wilder_atr(high, low, close, period)
    if not np.isfinite(atr).any():
        return line, trend

    hl2 = (high + low) / 2.0
    basic_lower = hl2 - multiplier * atr
    basic_upper = hl2 + multiplier * atr
    lower = np.full(n, np.nan, dtype=float)
    upper = np.full(n, np.nan, dtype=float)

    started = False
    for i in range(n):
        if not np.isfinite(atr[i]):
            continue
        if not started:
            up1 = basic_lower[i]
            dn1 = basic_upper[i]
            if i > 0 and np.isfinite(close[i - 1]) and close[i - 1] > up1:
                lower[i] = max(basic_lower[i], up1)
            else:
                lower[i] = basic_lower[i]
            if i > 0 and np.isfinite(close[i - 1]) and close[i - 1] < dn1:
                upper[i] = min(basic_upper[i], dn1)
            else:
                upper[i] = basic_upper[i]
            trend[i] = -1 if close[i] < up1 else 1
            started = True
        else:
            up1 = lower[i - 1]
            dn1 = upper[i - 1]
            if close[i - 1] > up1:
                lower[i] = max(basic_lower[i], up1)
            else:
                lower[i] = basic_lower[i]
            if close[i - 1] < dn1:
                upper[i] = min(basic_upper[i], dn1)
            else:
                upper[i] = basic_upper[i]
            prev = trend[i - 1]
            if prev == -1 and close[i] > dn1:
                trend[i] = 1
            elif prev == 1 and close[i] < up1:
                trend[i] = -1
            else:
                trend[i] = prev
        line[i] = lower[i] if trend[i] == 1 else upper[i]
    return line, trend
