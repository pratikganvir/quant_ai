"""Supertrend(3, 1) line, penny filter, and next-open fills."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from quant.indicators.supertrend import supertrend, wilder_atr
from quant.research.supertrend_monthly import (
    BUY_BPS,
    SELL_BPS,
    attach_signals,
    compile_book,
    is_non_stock,
    position_from_line,
)


def test_wilder_atr_and_supertrend_3_1_hand_values():
    high = np.array([10.0, 11.0, 12.0, 14.0, 13.0, 15.0])
    low = np.array([8.0, 9.0, 10.0, 11.0, 9.0, 12.0])
    close = np.array([9.0, 10.5, 11.0, 13.0, 9.5, 14.0])
    atr = wilder_atr(high, low, close, 3)
    assert np.isnan(atr[:2]).all()
    assert atr[2] == pytest.approx(2.0)
    assert atr[3] == pytest.approx(7.0 / 3.0)
    assert atr[4] == pytest.approx(26.0 / 9.0)
    assert atr[5] == pytest.approx(203.0 / 54.0)

    line, trend = supertrend(high, low, close, period=3, multiplier=1.0)
    assert trend[2] == 1 and line[2] == pytest.approx(9.0)
    assert trend[3] == 1 and line[3] == pytest.approx(61.0 / 6.0)
    assert trend[4] == -1 and line[4] == pytest.approx(125.0 / 9.0)
    assert trend[5] == 1 and line[5] == pytest.approx(526.0 / 54.0)
    # The plotted line is under the close in an uptrend and over it in a downtrend.
    assert close[2] > line[2]
    assert close[4] < line[4]
    assert close[5] > line[5]


def test_penny_blocks_entry_and_does_not_force_an_exit():
    close = np.array([np.nan, 30.0, 30.0, 18.0, 15.0, 16.0, 25.0, 10.0])
    line = np.array([np.nan, 20.0, 20.0, 10.0, 16.0, 12.0, 20.0, 12.0])
    hold_next = position_from_line(close, line, min_close=20.0)
    # 30 above 20: enter. 18 is still above the line: stay, even under ₹20.
    # 15 under the line: exit. 16 is above the line but under ₹20: stay out.
    # 25 above the line and the floor: enter. 10 under the line: exit.
    assert hold_next.tolist() == [False, True, True, True, False, False, True, False]


def test_non_stock_filter_keeps_operating_companies():
    assert is_non_stock("NIFTYBEES")
    assert is_non_stock("GOLDBEES")
    assert is_non_stock("LIQUIDBEES")
    assert not is_non_stock("RELIANCE")
    assert not is_non_stock("GOLDIAM")
    assert not is_non_stock("JETFREIGHT")
    assert not is_non_stock("PNBGILTS")


def _ohlc(symbol: str, close: np.ndarray, open_: np.ndarray | None = None) -> pd.DataFrame:
    close = np.asarray(close, dtype=float)
    open_ = close.copy() if open_ is None else np.asarray(open_, dtype=float)
    dates = pd.date_range("2020-01-01", periods=len(close), freq="MS")
    return pd.DataFrame(
        {
            "Date": dates,
            "Symbol": symbol,
            "Open": open_,
            "High": np.maximum(open_, close) + 1.0,
            "Low": np.minimum(open_, close) - 1.0,
            "Close": close,
        }
    )


def test_signal_ignores_a_later_close():
    close = np.array([20.0, 22.0, 24.0, 26.0, 28.0, 30.0, 21.0, 20.0, 19.0])
    base = attach_signals(_ohlc("AAA", close), min_close=20.0)
    shocked = close.copy()
    shocked[-1] = 100.0
    alt = attach_signals(_ohlc("AAA", shocked), min_close=20.0)
    cols = ["line", "hold_next", "hold"]
    pd.testing.assert_frame_equal(base.iloc[:-1][cols], alt.iloc[:-1][cols])


def test_book_is_equal_weight_and_costs_the_weight_change():
    dates = pd.to_datetime(["2020-01-01", "2020-01-01", "2020-02-01", "2020-02-01"])
    held = pd.DataFrame(
        {
            "Date": dates,
            "Symbol": ["AAA", "BBB", "AAA", "BBB"],
            "ret": [0.10, 0.30, 0.20, -0.10],
            "hold": [True, True, True, False],
            "prev_close": [40.0, 40.0, 40.0, 40.0],
        }
    )
    nifty = pd.Series([0.01, 0.02], index=pd.to_datetime(["2020-01-01", "2020-02-01"]))
    out = compile_book(held, nifty, min_close=20.0, buy_bps=BUY_BPS, sell_bps=SELL_BPS)
    monthly = out["monthly"]
    buy = BUY_BPS / 10_000.0
    sell = SELL_BPS / 10_000.0
    # January: both names, gross 20%, buy the whole book.
    assert monthly.loc[0, "gross"] == pytest.approx(0.20)
    assert monthly.loc[0, "cost"] == pytest.approx(buy)
    # February: only AAA. Weight of AAA goes 0.5 -> 1, BBB 0.5 -> 0.
    assert monthly.loc[1, "gross"] == pytest.approx(0.20)
    assert monthly.loc[1, "n_held"] == 1
    assert monthly.loc[1, "buy_frac"] == pytest.approx(0.5)
    assert monthly.loc[1, "sell_frac"] == pytest.approx(0.5)
    # Terminal liquidation is added on the last month.
    assert monthly.loc[1, "cost"] == pytest.approx(0.5 * buy + 0.5 * sell + sell)
