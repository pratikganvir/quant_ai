"""Gold futures trend book. The rules below are fixed before the result is read.

The traded price in research is an INR proxy for MCX gold: COMEX gold times
the previous session's USDINR close. The signal is dual-horizon time-series
momentum. The 3-month and 12-month returns must agree, which is the
intermediate pair from Moskowitz, Ooi and Pedersen. Size is inverse
volatility, capped. A small size change is ignored so the book is not
rebalanced every day. The order is filled at the next session's open.

Cash earns nothing. This module does not search parameters.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from quant.research.nifty_index_trend import path_stats

# One-way cost of trading one unit of notional, in bps. Covers MCX slippage,
# CTT on the sell, stamp, exchange and a discount-broker charge. A roll is the
# all-in cost of the calendar spread on the notional that is kept.
TRADE_BPS = 4.0
ROLL_BPS = 4.0

GRAMS_PER_TROY_OZ = 31.1034768
# MCX Gold Mini is 100 grams and the quote is INR per 10 grams.
MINI_GRAMS = 100.0
QUOTE_GRAMS = 10.0


@dataclass(frozen=True)
class GoldCost:
    trade_bps: float = TRADE_BPS
    roll_bps: float = ROLL_BPS


BASE_COST = GoldCost()
STRESS_COST = GoldCost(trade_bps=8.0, roll_bps=8.0)


@dataclass(frozen=True)
class GoldBook:
    """One frozen rule. ``long_short`` false keeps the short side flat."""

    fast: int = 63
    slow: int = 252
    vol_window: int = 20
    target_vol: float = 0.15
    max_leverage: float = 5.0
    long_short: bool = True
    rebalance_band: float = 0.5

    def __post_init__(self) -> None:
        if self.fast < 1 or self.slow <= self.fast:
            raise ValueError("slow lookback must be longer than fast")
        if self.vol_window < 2:
            raise ValueError("vol window must cover at least two returns")
        if self.target_vol <= 0 or self.max_leverage <= 0:
            raise ValueError("target vol and leverage cap must be positive")
        if self.rebalance_band < 0:
            raise ValueError("rebalance band cannot be negative")


def inr_gold_proxy(gold: pd.DataFrame, usdinr: pd.DataFrame) -> pd.DataFrame:
    """COMEX OHLC scaled into INR per troy ounce by the previous USDINR close.

    The FX print is lagged one session, so today's rupee close cannot enter
    today's gold price. Sessions before the first lagged FX print are dropped.
    """
    metal = _ohlc(gold)
    fx = usdinr.copy()
    fx["date"] = pd.to_datetime(fx["date"])
    fx = fx.sort_values("date").drop_duplicates("date", keep="last")
    fx_close = fx.set_index("date")["close"].astype(float).sort_index()
    calendar = pd.DatetimeIndex(metal["date"]).union(fx_close.index)
    lagged = fx_close.reindex(calendar).ffill().shift(1)
    scale = lagged.reindex(pd.DatetimeIndex(metal["date"])).to_numpy(dtype=float)
    keep = np.isfinite(scale)
    out = metal.loc[keep].copy().reset_index(drop=True)
    scale = scale[keep]
    for column in ("open", "high", "low", "close"):
        out[column] = out[column].to_numpy(dtype=float) * scale
    return out


def momentum_signal(close: pd.Series, book: GoldBook) -> pd.Series:
    """+1 when both horizons are up, -1 when both are down, else 0.

    Values before both lookbacks exist are missing. A long-only book stores
    0 instead of -1.
    """
    series = pd.Series(close, copy=False).astype(float).reset_index(drop=True)
    fast = series / series.shift(book.fast) - 1.0
    slow = series / series.shift(book.slow) - 1.0
    ready = fast.notna() & slow.notna()
    direction = pd.Series(np.nan, index=series.index, dtype=float)
    direction = direction.where(~ready, 0.0)
    direction = direction.mask(ready & (fast > 0.0) & (slow > 0.0), 1.0)
    short = -1.0 if book.long_short else 0.0
    direction = direction.mask(ready & (fast < 0.0) & (slow < 0.0), short)
    return direction


def realized_vol(close: pd.Series, window: int) -> pd.Series:
    """Annualised close-to-close vol using only returns that have already printed."""
    series = pd.Series(close, copy=False).astype(float).reset_index(drop=True)
    returns = series.pct_change()
    return returns.rolling(window, min_periods=window).std(ddof=1) * np.sqrt(252.0)


def desired_weight(close: pd.Series, book: GoldBook) -> pd.Series:
    """Signed notional / equity. Missing until the signal and the vol both exist."""
    direction = momentum_signal(close, book)
    vol = realized_vol(close, book.vol_window)
    tradable = direction.notna() & vol.notna() & (vol > 1e-8)
    leverage = (book.target_vol / vol).clip(lower=0.0, upper=book.max_leverage)
    weight = direction * leverage
    return weight.where(tradable)


def _sign(value: float) -> int:
    if value > 1e-12:
        return 1
    if value < -1e-12:
        return -1
    return 0


def held_weight(desired: pd.Series, dates: pd.Series, band: float) -> pd.Series:
    """Stick with the open position until the sign flips, the month turns, or the band breaks.

    ``dates[i + 1]`` is the session where an order from close ``i`` would fill.
    Using that date is the calendar, not a future price.
    """
    target = pd.Series(desired, copy=False).reset_index(drop=True).astype(float)
    when = pd.to_datetime(pd.Series(dates).reset_index(drop=True))
    if len(target) != len(when):
        raise ValueError("desired weight and dates must be the same length")
    held = 0.0
    started = False
    applied: list[float] = []
    for i, raw in enumerate(target.tolist()):
        if not np.isfinite(raw):
            applied.append(np.nan)
            continue
        desired_now = float(raw)
        if not started:
            held = desired_now
            started = True
            applied.append(held)
            continue
        roll = False
        if i + 1 < len(when):
            roll = when.iloc[i + 1].to_period("M") != when.iloc[i].to_period("M")
        sign_change = _sign(held) != _sign(desired_now)
        if roll or sign_change or abs(desired_now - held) >= band:
            held = desired_now
        applied.append(held)
    return pd.Series(applied, dtype=float)


def _drag(prev: float, new: float, *, roll: bool, cost: GoldCost) -> float:
    """Equity fraction paid at the open. A roll charges the spread on the overlap."""
    drag = abs(new - prev) * cost.trade_bps / 10_000.0
    if roll and prev * new > 0.0:
        drag += min(abs(prev), abs(new)) * cost.roll_bps / 10_000.0
    return drag


def open_to_open_legs(
    frame: pd.DataFrame,
    weight: pd.Series,
    cost: GoldCost = BASE_COST,
    *,
    rebalance_band: float = 0.5,
) -> pd.DataFrame:
    """Fill ``weight`` at the next open and earn the move to the open after that.

    ``weight`` is the desired notional at each close. The position that is
    actually carried respects ``rebalance_band``. Buy-and-hold is one unit of
    notional on the same opens, with the same cost schedule, starting from flat.
    """
    market = _ohlc(frame)
    applied = held_weight(weight, market["date"], rebalance_band)
    opens = market["open"].to_numpy(dtype=float)
    dates = market["date"]
    rows: list[dict] = []
    prev = 0.0
    bh_prev = 0.0
    for entry_i in range(1, len(market) - 1):
        decide_i = entry_i - 1
        raw = float(applied.iloc[decide_i])
        if not np.isfinite(raw):
            continue
        entry_px = float(opens[entry_i])
        exit_px = float(opens[entry_i + 1])
        if entry_px <= 0.0 or exit_px <= 0.0:
            continue
        position = float(raw)
        roll = dates.iloc[entry_i].to_period("M") != dates.iloc[entry_i - 1].to_period("M")
        market_ret = exit_px / entry_px - 1.0
        strategy_cost = _drag(prev, position, roll=roll, cost=cost)
        buy_hold_cost = _drag(bh_prev, 1.0, roll=roll, cost=cost)
        rows.append(
            {
                "signal_date": pd.Timestamp(dates.iloc[decide_i]),
                "entry_date": pd.Timestamp(dates.iloc[entry_i]),
                "exit_date": pd.Timestamp(dates.iloc[entry_i + 1]),
                "weight": position,
                "market_ret": market_ret,
                "cost": strategy_cost,
                "net_ret": position * market_ret - strategy_cost,
                "bh_cost": buy_hold_cost,
                "bh_net": market_ret - buy_hold_cost,
                "entry_px": entry_px,
                "exit_px": exit_px,
            }
        )
        prev = position
        bh_prev = 1.0
    return pd.DataFrame(rows)


def run_book(
    frame: pd.DataFrame,
    book: GoldBook,
    cost: GoldCost = BASE_COST,
) -> pd.DataFrame:
    """Signal from the close, size from the close, fill at the next open."""
    market = _ohlc(frame)
    weight = desired_weight(market["close"], book)
    return open_to_open_legs(market, weight, cost, rebalance_band=book.rebalance_band)


def slice_legs(
    legs: pd.DataFrame,
    *,
    start: str | None = None,
    end: str | None = None,
) -> pd.DataFrame:
    """Keep legs by entry date. Costs stay as charged on the continuous book."""
    if legs.empty:
        return legs.copy()
    mask = pd.Series(True, index=legs.index)
    entered = pd.to_datetime(legs["entry_date"])
    if start is not None:
        mask &= entered >= pd.Timestamp(start)
    if end is not None:
        mask &= entered <= pd.Timestamp(end)
    return legs.loc[mask].reset_index(drop=True)


def summarize(legs: pd.DataFrame) -> dict:
    """Strategy and buy-and-hold on the same opens."""
    empty_dates = pd.Series(dtype="datetime64[ns]")
    if legs.empty:
        return {
            "strategy": path_stats(pd.Series(dtype=float), empty_dates, empty_dates, periods_per_year=252.0),
            "buy_hold": path_stats(pd.Series(dtype=float), empty_dates, empty_dates, periods_per_year=252.0),
        }
    strategy = path_stats(legs["net_ret"], legs["entry_date"], legs["exit_date"], periods_per_year=252.0)
    buy_hold = path_stats(legs["bh_net"], legs["entry_date"], legs["exit_date"], periods_per_year=252.0)
    weight = legs["weight"].to_numpy(dtype=float)
    strategy["avg_abs_leverage"] = float(np.mean(np.abs(weight)))
    strategy["time_long"] = float(np.mean(weight > 1e-12))
    strategy["time_short"] = float(np.mean(weight < -1e-12))
    strategy["time_flat"] = float(np.mean(np.abs(weight) <= 1e-12))
    start = pd.Timestamp(legs["entry_date"].iloc[0])
    finish = pd.Timestamp(legs["exit_date"].iloc[-1])
    years = max((finish - start).days / 365.25, 1e-9)
    strategy["cost_per_year"] = float(legs["cost"].sum() / years)
    if strategy["cagr"] is not None and buy_hold["cagr"] is not None:
        strategy["excess_cagr"] = float(strategy["cagr"] - buy_hold["cagr"])
    else:
        strategy["excess_cagr"] = None
    return {
        "strategy": strategy,
        "buy_hold": buy_hold,
        "start": start.date().isoformat(),
        "end": finish.date().isoformat(),
    }


def year_returns(legs: pd.DataFrame) -> list[dict]:
    """Compounded return of legs entered in each calendar year."""
    if legs.empty:
        return []
    frame = legs.copy()
    frame["year"] = pd.to_datetime(frame["entry_date"]).dt.year
    rows: list[dict] = []
    for year, group in frame.groupby("year", sort=True):
        rows.append(
            {
                "year": int(year),
                "strategy": float(np.prod(1.0 + group["net_ret"].to_numpy(dtype=float)) - 1.0),
                "buy_hold": float(np.prod(1.0 + group["bh_net"].to_numpy(dtype=float)) - 1.0),
                "avg_abs_leverage": float(np.mean(np.abs(group["weight"].to_numpy(dtype=float)))),
            }
        )
    return rows


def inr_per_10g(inr_per_oz: float) -> float:
    """MCX-style quote: rupees per 10 grams from rupees per troy ounce."""
    if inr_per_oz <= 0.0:
        raise ValueError("price must be positive")
    return float(inr_per_oz) / GRAMS_PER_TROY_OZ * QUOTE_GRAMS


def gold_mini_lots(equity: float, weight: float, inr_per_oz: float) -> int:
    """Whole MCX Gold Mini lots for this equity and signed leverage.

    Contract value is the per-10g quote times 10 (100 grams). Odd notional
    is left in cash. The sign of the result is the side.
    """
    if equity < 0.0:
        raise ValueError("equity must be non-negative")
    quote = inr_per_10g(inr_per_oz)
    contract = quote * (MINI_GRAMS / QUOTE_GRAMS)
    lots = int(np.floor(equity * abs(weight) / contract + 1e-9))
    return lots * _sign(weight)


def _ohlc(frame: pd.DataFrame) -> pd.DataFrame:
    out = frame.copy()
    out["date"] = pd.to_datetime(out["date"])
    out = out.sort_values("date").drop_duplicates("date", keep="last").reset_index(drop=True)
    for column in ("open", "close"):
        if column not in out.columns:
            raise ValueError(f"price frame needs {column}")
        out[column] = out[column].astype(float)
    if "high" not in out.columns:
        out["high"] = np.maximum(out["open"], out["close"])
    if "low" not in out.columns:
        out["low"] = np.minimum(out["open"], out["close"])
    return out
