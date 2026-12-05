"""No-lookahead, cost and lot-size checks for the gold futures book."""

from __future__ import annotations

import numpy as np
import pandas as pd

from quant.research.gold_futures import (
    BASE_COST,
    GoldBook,
    desired_weight,
    gold_mini_lots,
    held_weight,
    inr_gold_proxy,
    inr_per_10g,
    momentum_signal,
    open_to_open_legs,
    run_book,
)


def _frame(closes: list[float], opens: list[float] | None = None, start: str = "2020-01-01") -> pd.DataFrame:
    dates = pd.bdate_range(start, periods=len(closes))
    open_px = closes if opens is None else opens
    return pd.DataFrame({"date": dates, "open": open_px, "close": closes})


def test_inr_proxy_uses_the_previous_fx_close():
    gold = pd.DataFrame(
        {
            "date": pd.to_datetime(["2020-01-02", "2020-01-03"]),
            "open": [10.0, 20.0],
            "close": [11.0, 22.0],
        }
    )
    fx = pd.DataFrame(
        {
            "date": pd.to_datetime(["2020-01-01", "2020-01-02", "2020-01-03"]),
            "close": [50.0, 80.0, 100.0],
        }
    )
    proxy = inr_gold_proxy(gold, fx)
    assert list(proxy["open"]) == [500.0, 1600.0]
    assert list(proxy["close"]) == [550.0, 1760.0]


def test_momentum_signal_ignores_the_future_and_needs_both_horizons():
    close = pd.Series(np.linspace(100, 160, 40))
    book = GoldBook(fast=3, slow=6, vol_window=4)
    full = momentum_signal(close, book)
    trimmed = momentum_signal(close.iloc[:-1], book)
    pd.testing.assert_series_equal(full.iloc[:-1].reset_index(drop=True), trimmed.reset_index(drop=True))
    assert full.iloc[:5].isna().all()
    assert full.iloc[10] == 1.0


def test_long_only_book_does_not_short_a_downtrend():
    up = np.linspace(100, 140, 12)
    down = np.linspace(130, 40, 12)
    book = GoldBook(fast=3, slow=6, vol_window=4, long_short=False)
    signal = momentum_signal(pd.Series(np.r_[up, down]), book)
    assert signal.iloc[-1] == 0.0
    both = momentum_signal(pd.Series(np.r_[up, down]), GoldBook(fast=3, slow=6, vol_window=4))
    assert both.iloc[-1] == -1.0


def test_leverage_is_capped_and_does_not_see_the_next_close():
    close = pd.Series(np.linspace(100, 180, 30))
    book = GoldBook(fast=3, slow=6, vol_window=4, target_vol=5.0, max_leverage=2.0)
    full = desired_weight(close, book)
    trimmed = desired_weight(close.iloc[:-1], book)
    pd.testing.assert_series_equal(full.iloc[:-1].reset_index(drop=True), trimmed.reset_index(drop=True))
    live = full.dropna()
    assert live.max() <= 2.0 + 1e-12
    assert live.min() >= 0.0


def test_band_keeps_a_small_resize_and_a_month_turn_snaps():
    dates = pd.to_datetime(["2020-01-30", "2020-01-31", "2020-02-03"])
    applied = held_weight(pd.Series([2.0, 2.2, 2.2]), dates, band=0.5)
    # The January close is the decision that rolls at the February open, so size snaps there.
    assert list(applied) == [2.0, 2.2, 2.2]


def test_fill_is_the_next_open_and_entry_is_charged_once():
    # Decision at index 1 (weight 2) fills at the index-2 open and earns the move to index 3.
    frame = _frame([100, 100, 100, 100], opens=[100, 100, 110, 121])
    legs = open_to_open_legs(frame, pd.Series([np.nan, 2.0, 2.0, 2.0]), BASE_COST, rebalance_band=0.0)
    assert len(legs) == 1
    assert legs["signal_date"].iloc[0] < legs["entry_date"].iloc[0]
    assert legs["weight"].iloc[0] == 2.0
    assert legs["market_ret"].iloc[0] == 121 / 110 - 1
    assert legs["cost"].iloc[0] == 2.0 * BASE_COST.trade_bps / 10_000
    assert legs["net_ret"].iloc[0] == 2.0 * (121 / 110 - 1) - legs["cost"].iloc[0]


def test_roll_charges_the_overlap_when_the_position_is_kept():
    dates = pd.to_datetime(["2020-01-30", "2020-01-31", "2020-02-03", "2020-02-04"])
    frame = pd.DataFrame(
        {
            "date": dates,
            "open": [100.0, 100.0, 100.0, 100.0],
            "close": [100.0, 100.0, 100.0, 100.0],
        }
    )
    legs = open_to_open_legs(frame, pd.Series([1.0, 1.0, 1.0, 1.0]), BASE_COST, rebalance_band=0.5)
    # First leg enters on 31 Jan. Second leg is the February open and rolls a 1x book.
    assert len(legs) == 2
    assert legs["cost"].iloc[0] == BASE_COST.trade_bps / 10_000
    assert legs["cost"].iloc[1] == BASE_COST.roll_bps / 10_000
    assert legs["net_ret"].iloc[1] == -BASE_COST.roll_bps / 10_000


def test_flat_book_earns_nothing_while_buy_hold_takes_the_move():
    frame = _frame([100, 100, 100, 100], opens=[100, 100, 100, 110])
    legs = open_to_open_legs(frame, pd.Series([0.0, 0.0, 0.0, 0.0]), BASE_COST, rebalance_band=0.0)
    assert (legs["net_ret"] == 0.0).all()
    move = legs.loc[legs["market_ret"] > 0].iloc[0]
    assert move["bh_net"] == (110 / 100 - 1)


def test_run_book_on_a_clean_uptrend_is_long():
    close = list(np.linspace(100, 160, 40))
    frame = _frame(close)
    book = GoldBook(fast=3, slow=6, vol_window=4, target_vol=0.10, max_leverage=3.0, rebalance_band=0.0)
    legs = run_book(frame, book)
    assert not legs.empty
    assert (legs["weight"] > 0).all()
    assert (legs["signal_date"] < legs["entry_date"]).all()


def test_mini_lot_count_uses_a_100_gram_contract():
    # 31,103.4768 INR per ounce is 10,000 INR per 10 grams, so the mini is 1 lakh.
    price = 31_103.4768
    assert inr_per_10g(price) == 10_000.0
    assert gold_mini_lots(250_000, 1.0, price) == 2
    assert gold_mini_lots(250_000, -1.0, price) == -2
    assert gold_mini_lots(50_000, 1.0, price) == 0
