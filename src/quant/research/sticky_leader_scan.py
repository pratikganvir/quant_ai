"""Sticky-leader month-end list.

The signal uses only data through the month that just closed. The next open
is not required. A name is bought at that open if the open is a positive price.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import numpy as np
import pandas as pd

SIDE_NAMES = 5


@dataclass(frozen=True)
class TargetName:
    symbol: str
    weight: float
    rank: float
    close: float
    average: float


@dataclass(frozen=True)
class ScanResult:
    signal_month: date
    gate_on: bool
    benchmark_close: float
    benchmark_average: float
    targets: tuple[TargetName, ...]

    @property
    def symbols(self) -> set[str]:
        return {row.symbol for row in self.targets}


def _wide(panel: pd.DataFrame, column: str) -> pd.DataFrame:
    frame = panel.pivot_table(index="Date", columns="Symbol", values=column, aggfunc="last")
    frame.index = pd.to_datetime(frame.index)
    return frame.sort_index()


def scan_sticky_leader(panel: pd.DataFrame, holdings: dict[str, float] | None = None) -> ScanResult:
    """Build the book from the last month in ``panel``.

    ``holdings`` is the book already owned, symbol to weight. An empty dict
    is a cash account: nothing is carried, and the list is the fresh top five.
    """
    held = {symbol: float(weight) for symbol, weight in (holdings or {}).items() if weight > 0}
    close = _wide(panel, "Close")
    volume = _wide(panel, "Volume")
    if len(close) < 14 or "NIFTYBEES" not in close.columns:
        raise ValueError("Need at least 14 month-end bars, including NIFTYBEES.")

    signal = close.index[-1]
    bench = close["NIFTYBEES"]
    bench_close = float(bench.iloc[-1])
    bench_average = float(bench.iloc[-12:].mean())
    gate_on = bench_close >= bench_average
    if not gate_on:
        return ScanResult(signal.date(), False, bench_close, bench_average, ())

    universe = [column for column in close.columns if column != "NIFTYBEES"]
    px = close.iloc[-1]
    extreme = (close.pct_change() > 1.5) | (close.pct_change() < -0.75)
    bad = extreme.iloc[-13:].any()
    median_volume = volume.iloc[-12:][universe].median()
    priced = px[universe][(px[universe] >= 20) & np.isfinite(px[universe])].index
    liquid = list(median_volume.reindex(priced).dropna().nlargest(200).index)
    momentum = (close.iloc[-2][liquid] / close.iloc[-14][liquid] - 1).replace(
        [np.inf, -np.inf], np.nan
    ).dropna()
    momentum = momentum.loc[~bad.reindex(momentum.index).fillna(False).astype(bool)]
    momentum = momentum.sort_values(ascending=False)
    average = close.rolling(10).mean().iloc[-1]
    eligible: list[str] = []
    for symbol in momentum.index:
        own_average = average.get(symbol, np.nan)
        own_close = px.get(symbol, np.nan)
        if np.isfinite(own_average) and np.isfinite(own_close) and float(own_close) >= float(own_average):
            eligible.append(str(symbol))

    ranked = [str(symbol) for symbol in momentum.index]
    confirmed = eligible[:SIDE_NAMES]
    keep = [symbol for symbol in held if symbol in set(eligible) and symbol in set(ranked)]
    chosen = list(keep)
    for symbol in confirmed:
        if symbol not in chosen:
            chosen.append(symbol)
        if len(chosen) == SIDE_NAMES:
            break
    if len(chosen) > SIDE_NAMES:
        chosen = sorted(chosen, key=lambda symbol: float(momentum.get(symbol, -np.inf)), reverse=True)[:SIDE_NAMES]

    positive = pd.Series({symbol: max(float(momentum.get(symbol, 0.0)), 0.0) for symbol in chosen})
    if positive.empty or float(positive.sum()) <= 0:
        weights = {symbol: 1.0 / len(chosen) for symbol in chosen} if chosen else {}
    else:
        weights = {symbol: float(value) / float(positive.sum()) for symbol, value in positive.items()}

    targets = tuple(
        TargetName(
            symbol=symbol,
            weight=weights[symbol],
            rank=float(momentum.get(symbol, np.nan)),
            close=float(px[symbol]),
            average=float(average[symbol]),
        )
        for symbol in sorted(chosen, key=lambda symbol: weights[symbol], reverse=True)
    )
    return ScanResult(signal.date(), True, bench_close, bench_average, targets)
