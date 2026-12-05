"""VWAP stretch: fill, stop-first, range filter, and train-only selection."""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd

from quant.research.intraday_1m.vwap_stretch import (
    StretchParams,
    Trade,
    run_session,
    select_params,
    sessions_from_frame,
)


def _frame(prices: list[float], *, symbol: str = "RELIANCE", day: str = "2026-04-15") -> pd.DataFrame:
    start = pd.Timestamp(f"{day} 09:15", tz="Asia/Kolkata")
    idx = pd.date_range(start, periods=len(prices), freq="min")
    px = np.asarray(prices, dtype=float)
    return pd.DataFrame(
        {
            "datetime": idx,
            "symbol": symbol,
            "open": px,
            "high": px + 0.05,
            "low": px - 0.05,
            "close": px,
            "volume": 1_000.0,
        }
    )


def _flat_then(n_flat: int, tail: list[float]) -> list[float]:
    return [100.0] * n_flat + tail


def test_fade_long_reaches_vwap():
    # 10:45 is 90 minutes after 09:15. Dip there, then trade back through VWAP.
    prices = _flat_then(90, [99.4] + [99.55] * 5 + [100.2] * 280)
    frame = _frame(prices)
    # Open a path the stop cannot catch: lift the recovery highs explicitly.
    frame.loc[96:, "high"] = 100.3
    frame.loc[91:95, "low"] = 99.5
    session = sessions_from_frame(frame)[0]
    trade = run_session(session, StretchParams("fade", 0.0045, 0.004))
    assert trade is not None
    assert trade.side == "long"
    assert trade.reason == "target"
    assert trade.gross > 0


def test_same_bar_stop_beats_target():
    prices = _flat_then(90, [99.4] + [99.6] * 280)
    frame = _frame(prices)
    # Entry is the bar after the signal. Pierce both stop and target on that bar.
    entry_row = 91
    frame.loc[entry_row, "open"] = 99.6
    frame.loc[entry_row, "low"] = 90.0
    frame.loc[entry_row, "high"] = 110.0
    session = sessions_from_frame(frame)[0]
    trade = run_session(session, StretchParams("fade", 0.0045, 0.004))
    assert trade is not None
    assert trade.reason == "stop"
    assert trade.gross < 0


def test_wide_open_is_skipped():
    prices = [100.0] * 370
    frame = _frame(prices)
    frame.loc[0, "high"] = 102.0
    frame.loc[0, "low"] = 98.0
    frame.loc[90, "close"] = 99.0
    frame.loc[90, "low"] = 98.9
    session = sessions_from_frame(frame)[0]
    assert run_session(session, StretchParams("fade", 0.0045, 0.004)) is None


def test_select_stands_aside_when_train_is_not_positive():
    def _trade(direction: str, gross: float) -> Trade:
        return Trade(
            "RELIANCE",
            date(2026, 1, 2),
            "2026-01",
            direction,  # type: ignore[arg-type]
            0.003,
            0.004,
            "long",
            gross,
            "time",
            1,
            100.0,
            101.0,
        )

    grid = [StretchParams("fade", 0.003, 0.004), StretchParams("continue", 0.003, 0.004)]
    losing = {
        grid[0].key(): [_trade("fade", -0.002) for _ in range(40)],
        grid[1].key(): [_trade("continue", -0.001) for _ in range(40)],
    }
    assert select_params(losing, grid, {"2026-01"}, cost=0.001, min_trades=40) is None

    winning = {
        grid[0].key(): [_trade("fade", 0.01) for _ in range(40)],
        grid[1].key(): [_trade("continue", 0.002) for _ in range(40)],
    }
    chosen = select_params(winning, grid, {"2026-01"}, cost=0.001, min_trades=40)
    assert chosen is not None
    assert chosen.direction == "fade"
