"""No-lookahead and cost checks for the Nifty timing book."""

from __future__ import annotations

import numpy as np
import pandas as pd

from quant.research.nifty_index_trend import (
    BASE_COST,
    daily_timing_legs,
    faber_signal,
    monthly_table,
    monthly_timing_legs,
    regime_signal,
    transition_cost_bps,
)


def _month_bars(close: np.ndarray, opens: np.ndarray) -> pd.DataFrame:
    dates = pd.date_range("2000-01-01", periods=len(close), freq="MS")
    return pd.DataFrame(
        {
            "date": dates,
            "open": opens,
            "high": np.maximum(opens, close),
            "low": np.minimum(opens, close),
            "close": close,
            "volume": np.zeros(len(close)),
        }
    )


def test_transition_costs_entry_roll_and_exit():
    assert transition_cost_bps(0, 1, roll=True, cost=BASE_COST) == BASE_COST.entry_bps
    assert transition_cost_bps(1, 1, roll=True, cost=BASE_COST) == BASE_COST.roll_bps
    assert transition_cost_bps(1, 1, roll=False, cost=BASE_COST) == 0.0
    assert transition_cost_bps(1, 0, roll=True, cost=BASE_COST) == BASE_COST.exit_bps
    assert transition_cost_bps(0, 0, roll=True, cost=BASE_COST) == 0.0


def test_regime_signal_ignores_the_future():
    close = pd.Series(np.linspace(100, 220, 36))
    full = regime_signal(close)
    trimmed = regime_signal(close.iloc[:-1])
    pd.testing.assert_series_equal(
        full.iloc[:-1].reset_index(drop=True),
        trimmed.reset_index(drop=True),
    )


def test_regime_is_long_in_an_uptrend_and_flat_after_a_crash():
    up = np.linspace(100, 200, 24)
    down = np.linspace(190, 80, 12)
    signal = regime_signal(pd.Series(np.r_[up, down]))
    assert signal.iloc[20] == 1
    assert signal.iloc[-1] == 0


def test_faber_signal_is_nan_until_the_average_exists():
    signal = faber_signal(pd.Series(np.arange(1, 15, dtype=float)), sma_months=10)
    assert signal.iloc[:9].isna().all()
    assert signal.iloc[9] == 1


def test_monthly_leg_uses_next_open_and_charges_entry_then_roll():
    close = 100 + np.arange(16, dtype=float)
    opens = np.full(16, 100.0)
    opens[13] = 100.0
    opens[14] = 110.0
    opens[15] = 110.0
    legs = monthly_timing_legs(_month_bars(close, opens), regime_signal(pd.Series(close)))
    assert len(legs) == 2
    assert list(legs["position"]) == [1, 1]
    assert legs["net_ret"].iloc[0] == (110 / 100 - 1) - BASE_COST.entry_bps / 10_000
    assert legs["net_ret"].iloc[1] == -BASE_COST.roll_bps / 10_000
    assert legs["points"].iloc[0] == 10 - BASE_COST.entry_bps / 10_000 * 100


def test_flat_signal_earns_nothing_while_buy_hold_takes_the_market():
    close = 100 + np.arange(16, dtype=float)
    opens = 100 + np.arange(16, dtype=float)
    signal = regime_signal(pd.Series(close)) * 0.0
    signal.iloc[:12] = np.nan
    legs = monthly_timing_legs(_month_bars(close, opens), signal)
    assert (legs["position"] == 0).all()
    assert legs["net_ret"].sum() == 0
    assert legs["bh_net"].sum() != 0


def test_always_long_matches_buy_hold():
    close = 100 + np.arange(16, dtype=float)
    opens = 50 + np.arange(16, dtype=float)
    signal = pd.Series(np.nan, index=range(16))
    signal.iloc[12:] = 1.0
    legs = monthly_timing_legs(_month_bars(close, opens), signal)
    assert np.allclose(legs["net_ret"], legs["bh_net"])


def test_appending_a_month_does_not_change_closed_legs():
    close = 100 + np.arange(17, dtype=float)
    opens = 80 + np.arange(17, dtype=float)
    base = _month_bars(close[:16], opens[:16])
    longer = _month_bars(close, opens)
    base_legs = monthly_timing_legs(base, regime_signal(monthly_table(base)["close"]))
    long_legs = monthly_timing_legs(longer, regime_signal(monthly_table(longer)["close"]))
    assert len(long_legs) == len(base_legs) + 1
    assert np.allclose(long_legs["net_ret"].iloc[:-1], base_legs["net_ret"])


def test_daily_fill_is_the_next_open_and_a_same_month_hold_does_not_roll():
    dates = pd.to_datetime(
        ["2020-01-02", "2020-01-03", "2020-01-06", "2020-01-07", "2020-01-08", "2020-01-09", "2020-01-10"]
    )
    price = np.full(len(dates), 100.0)
    daily = pd.DataFrame(
        {"date": dates, "open": price, "high": price, "low": price, "close": price, "volume": 0}
    )
    signal = pd.Series([np.nan, np.nan, 1, 1, 0, 0, 0])
    legs = daily_timing_legs(daily, signal)
    assert list(legs["position"]) == [1, 1, 0]
    assert legs["entry_date"].iloc[0] == pd.Timestamp("2020-01-07")
    assert legs["net_ret"].iloc[0] == -BASE_COST.entry_bps / 10_000
    assert legs["net_ret"].iloc[1] == 0
    assert legs["net_ret"].iloc[2] == -BASE_COST.exit_bps / 10_000
    assert list(legs["cost_bps"]) == [BASE_COST.entry_bps, 0.0, BASE_COST.exit_bps]
