"""Nifty timing with rules fixed before the result is known.

The primary rule is the benchmark filter already used by the regime-momentum
book: month-end close at or above its 12-month average, and the 12-month
return at least zero. The position is filled at the next session's open and
is otherwise flat. Two published cousins are reported beside it and are not
used to pick a new parameter: Faber's 10-month average, and a 200-day average.

Costs are a retail Nifty future. Cash earns nothing. The series is the price
index, so dividends are not included.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

# Sell-side STT on equity futures is 2 bps of notional (from Oct 2024; older
# years were 1.25 bps, so this overstates history). Entry adds about 0.5 bps
# of stamp, exchange, SEBI and GST plus 1.5 bps of slippage. A roll is the
# sell of the old contract plus a tighter calendar-spread fill.
ENTRY_BPS = 2.0
EXIT_BPS = 4.0
ROLL_BPS = 3.5


@dataclass(frozen=True)
class FuturesCost:
    entry_bps: float = ENTRY_BPS
    exit_bps: float = EXIT_BPS
    roll_bps: float = ROLL_BPS


BASE_COST = FuturesCost()
STRESS_COST = FuturesCost(entry_bps=4.0, exit_bps=8.0, roll_bps=7.0)

# Price-index dividends are about 1.2%/year. While the rule is flat it does
# not collect them, so a comparison with buy-and-hold on the price index
# flatters the rule by roughly this yield times the fraction of time spent flat.
DIVIDEND_YIELD = 0.012


def transition_cost_bps(prev: int, new: int, *, roll: bool, cost: FuturesCost) -> float:
    """Bps of notional charged at the open where the position is set."""
    prev_i = 1 if int(prev) == 1 else 0
    new_i = 1 if int(new) == 1 else 0
    if prev_i == new_i:
        if new_i == 1 and roll:
            return float(cost.roll_bps)
        return 0.0
    if new_i == 1:
        return float(cost.entry_bps)
    return float(cost.exit_bps)


def monthly_table(daily: pd.DataFrame) -> pd.DataFrame:
    """One row per calendar month: first open and last close. No future bars."""
    frame = daily.copy()
    frame["date"] = pd.to_datetime(frame["date"])
    frame = frame.sort_values("date").drop_duplicates("date", keep="last")
    frame["month"] = frame["date"].dt.to_period("M")
    rows: list[dict] = []
    for month, group in frame.groupby("month", sort=True):
        rows.append(
            {
                "month": str(month),
                "open_date": pd.Timestamp(group["date"].iloc[0]),
                "close_date": pd.Timestamp(group["date"].iloc[-1]),
                "open": float(group["open"].iloc[0]),
                "close": float(group["close"].iloc[-1]),
            }
        )
    return pd.DataFrame(rows)


def regime_signal(
    close: pd.Series,
    *,
    sma_months: int = 12,
    min_return: float = 0.0,
) -> pd.Series:
    """1 when close >= SMA and trailing return >= floor. NaN until both exist."""
    series = pd.Series(close, copy=False).astype(float).reset_index(drop=True)
    average = series.rolling(sma_months, min_periods=sma_months).mean()
    trailing = series / series.shift(sma_months) - 1.0
    ready = average.notna() & trailing.notna()
    on = (series >= average) & (trailing >= min_return)
    return on.astype(float).where(ready)


def faber_signal(close: pd.Series, *, sma_months: int = 10) -> pd.Series:
    """1 when close is strictly above its SMA. NaN until the average exists."""
    series = pd.Series(close, copy=False).astype(float).reset_index(drop=True)
    average = series.rolling(sma_months, min_periods=sma_months).mean()
    return (series > average).astype(float).where(average.notna())


def sma_signal(close: pd.Series, *, window: int = 200) -> pd.Series:
    """1 when close is strictly above its SMA. NaN until the average exists."""
    series = pd.Series(close, copy=False).astype(float).reset_index(drop=True)
    average = series.rolling(window, min_periods=window).mean()
    return (series > average).astype(float).where(average.notna())


def _position(value: float) -> int:
    if value is None or not np.isfinite(value):
        return 0
    return 1 if float(value) >= 0.5 else 0


def mark_legs(
    market: pd.DataFrame,
    signal: pd.Series,
    cost: FuturesCost,
    *,
    roll_flags: pd.Series | None = None,
) -> pd.DataFrame:
    """Apply a 0/1 signal to open-to-open legs. Warmup months stay out.

    ``market`` rows are ordered in time and carry ``signal_i``, ``entry_date``,
    ``exit_date``, ``entry_px``, ``exit_px``, ``market_ret``. The signal is
    aligned to ``signal_i``. A missing signal is flat. Buy-and-hold uses the
    same legs and the same cost schedule, starting from flat.
    """
    if market.empty:
        return market.copy()
    sig = pd.Series(signal).reset_index(drop=True).astype(float)
    ready = np.flatnonzero(np.isfinite(sig.to_numpy()))
    if len(ready) == 0:
        return market.iloc[0:0].copy()
    first = int(ready[0])
    keep = market.loc[market["signal_i"] >= first].reset_index(drop=True)
    if keep.empty:
        return keep
    if "_src" not in keep.columns:
        keep["_src"] = np.arange(len(keep))
    if roll_flags is None:
        flag_source = pd.Series(True, index=range(len(market)))
    else:
        flag_source = pd.Series(roll_flags).reset_index(drop=True)
        if len(flag_source) != len(market):
            raise ValueError("roll_flags must have one value per market leg")

    prev = 0
    bh_prev = 0
    positions: list[int] = []
    net: list[float] = []
    bh_net: list[float] = []
    cost_bps: list[float] = []
    points: list[float] = []
    bh_points: list[float] = []
    src = keep["_src"].tolist()

    for n, row in enumerate(keep.itertuples(index=False)):
        raw = float(sig.iloc[int(row.signal_i)])
        pos = _position(raw)
        roll = bool(flag_source.iloc[int(src[n])])
        charged = transition_cost_bps(prev, pos, roll=roll, cost=cost)
        bh_charged = transition_cost_bps(bh_prev, 1, roll=roll, cost=cost)
        entry_px = float(row.entry_px)
        exit_px = float(row.exit_px)
        positions.append(pos)
        cost_bps.append(charged)
        net.append(pos * float(row.market_ret) - charged / 10_000.0)
        bh_net.append(float(row.market_ret) - bh_charged / 10_000.0)
        points.append(pos * (exit_px - entry_px) - charged / 10_000.0 * entry_px)
        bh_points.append((exit_px - entry_px) - bh_charged / 10_000.0 * entry_px)
        prev = pos
        bh_prev = 1

    out = keep.drop(columns=["_src"], errors="ignore").copy()
    out["position"] = positions
    out["cost_bps"] = cost_bps
    out["net_ret"] = net
    out["bh_net"] = bh_net
    out["points"] = points
    out["bh_points"] = bh_points
    return out


def _with_source(frame: pd.DataFrame) -> pd.DataFrame:
    out = frame.reset_index(drop=True).copy()
    out["_src"] = np.arange(len(out))
    return out


def monthly_market_legs(monthly: pd.DataFrame) -> pd.DataFrame:
    """Open of month i+1 to open of month i+2, decided by the close of month i."""
    rows: list[dict] = []
    last = len(monthly) - 2
    for i in range(last):
        entry_px = float(monthly.loc[i + 1, "open"])
        exit_px = float(monthly.loc[i + 2, "open"])
        if entry_px <= 0 or exit_px <= 0:
            continue
        rows.append(
            {
                "signal_i": i,
                "entry_date": pd.Timestamp(monthly.loc[i + 1, "open_date"]),
                "exit_date": pd.Timestamp(monthly.loc[i + 2, "open_date"]),
                "entry_px": entry_px,
                "exit_px": exit_px,
                "market_ret": exit_px / entry_px - 1.0,
            }
        )
    return _with_source(pd.DataFrame(rows))


def monthly_timing_legs(
    daily: pd.DataFrame,
    signal: pd.Series,
    cost: FuturesCost = BASE_COST,
) -> pd.DataFrame:
    """Month-end signal, next month's open, flat otherwise. Every boundary can roll."""
    monthly = monthly_table(daily)
    if len(signal) != len(monthly):
        raise ValueError("signal must have one value per calendar month")
    return mark_legs(monthly_market_legs(monthly), signal, cost)


def daily_timing_legs(
    daily: pd.DataFrame,
    signal: pd.Series,
    cost: FuturesCost = BASE_COST,
) -> pd.DataFrame:
    """Signal at close t, fill at open t+1, earn the move to the next open.

    A roll is charged only when a long position is kept across a calendar-month
    boundary. A flip on that morning pays the flip, not an extra roll.
    """
    frame = daily.copy()
    frame["date"] = pd.to_datetime(frame["date"])
    frame = frame.sort_values("date").drop_duplicates("date", keep="last").reset_index(drop=True)
    sig = pd.Series(signal).reset_index(drop=True).astype(float)
    if len(sig) != len(frame):
        raise ValueError("signal must have one value per session")
    opens = frame["open"].to_numpy(dtype=float)
    dates = frame["date"]
    rows: list[dict] = []
    last = len(frame) - 1
    for entry_i in range(1, last):
        decide_i = entry_i - 1
        entry_px = float(opens[entry_i])
        exit_px = float(opens[entry_i + 1])
        if entry_px <= 0 or exit_px <= 0:
            continue
        boundary = dates.iloc[entry_i].to_period("M") != dates.iloc[entry_i - 1].to_period("M")
        rows.append(
            {
                "signal_i": decide_i,
                "entry_date": pd.Timestamp(dates.iloc[entry_i]),
                "exit_date": pd.Timestamp(dates.iloc[entry_i + 1]),
                "entry_px": entry_px,
                "exit_px": exit_px,
                "market_ret": exit_px / entry_px - 1.0,
                "_roll": bool(boundary),
            }
        )
    market = _with_source(pd.DataFrame(rows))
    if market.empty:
        return market
    rolls = market["_roll"].tolist()
    market = market.drop(columns=["_roll"])
    return mark_legs(market, sig, cost, roll_flags=pd.Series(rolls))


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


def _max_drawdown(equity: np.ndarray) -> tuple[float, int, int]:
    peak = np.maximum.accumulate(equity)
    drawdown = equity / peak - 1.0
    trough = int(np.argmin(drawdown))
    peak_i = int(np.argmax(equity[: trough + 1]))
    return float(drawdown[trough]), peak_i, trough


def path_stats(
    rets: pd.Series,
    entry_dates: pd.Series,
    exit_dates: pd.Series,
    *,
    periods_per_year: float,
) -> dict[str, float | str | None]:
    """CAGR, drawdown and Sharpe from a return series. Empty input returns nulls."""
    empty: dict[str, float | str | None] = {
        "n": 0,
        "total_return": None,
        "cagr": None,
        "max_drawdown": None,
        "sharpe": None,
        "profit_factor": None,
        "worst": None,
        "best": None,
        "dd_peak": None,
        "dd_trough": None,
    }
    if rets.empty:
        return empty
    values = rets.to_numpy(dtype=float)
    equity = np.cumprod(np.r_[1.0, 1.0 + values])
    total = float(equity[-1] - 1.0)
    start = pd.Timestamp(entry_dates.iloc[0])
    finish = pd.Timestamp(exit_dates.iloc[-1])
    days = (finish - start).days
    cagr = None
    if days > 0 and equity[-1] > 0:
        cagr = float(equity[-1] ** (365.25 / days) - 1.0)
    max_dd, peak_i, trough_i = _max_drawdown(equity)
    sharpe = None
    if len(values) > 1 and float(np.std(values, ddof=1)) > 0:
        sharpe = float(np.mean(values) / np.std(values, ddof=1) * np.sqrt(periods_per_year))
    gains = float(values[values > 0].sum())
    losses = float(-values[values < 0].sum())
    profit_factor = None if losses == 0 else gains / losses
    peak_date = start if peak_i == 0 else pd.Timestamp(exit_dates.iloc[peak_i - 1])
    trough_date = start if trough_i == 0 else pd.Timestamp(exit_dates.iloc[trough_i - 1])
    return {
        "n": int(len(values)),
        "total_return": total,
        "cagr": cagr,
        "max_drawdown": max_dd,
        "sharpe": sharpe,
        "profit_factor": None if profit_factor is None else float(profit_factor),
        "worst": float(values.min()),
        "best": float(values.max()),
        "dd_peak": peak_date.date().isoformat(),
        "dd_trough": trough_date.date().isoformat(),
    }


def summarize(legs: pd.DataFrame, *, periods_per_year: float) -> dict:
    """Strategy and buy-and-hold on the same legs."""
    if legs.empty:
        return {"strategy": path_stats(pd.Series(dtype=float), pd.Series(dtype="datetime64[ns]"), pd.Series(dtype="datetime64[ns]"), periods_per_year=periods_per_year)}
    strategy = path_stats(legs["net_ret"], legs["entry_date"], legs["exit_date"], periods_per_year=periods_per_year)
    buy_hold = path_stats(legs["bh_net"], legs["entry_date"], legs["exit_date"], periods_per_year=periods_per_year)
    position = legs["position"].to_numpy(dtype=int)
    entries = 0
    prev = 0
    for pos in position:
        if prev == 0 and int(pos) == 1:
            entries += 1
        prev = int(pos)
    time_in = float(position.mean())
    strategy["time_in_market"] = time_in
    strategy["entries"] = entries
    strategy["points"] = float(legs["points"].sum())
    strategy["bh_points"] = float(legs["bh_points"].sum())
    flat = 1.0 - time_in
    strategy["dividend_haircut"] = DIVIDEND_YIELD * flat
    if strategy["cagr"] is not None and buy_hold["cagr"] is not None:
        strategy["excess_cagr"] = float(strategy["cagr"] - buy_hold["cagr"])
        strategy["excess_cagr_after_dividend"] = float(strategy["excess_cagr"] - DIVIDEND_YIELD * flat)
    else:
        strategy["excess_cagr"] = None
        strategy["excess_cagr_after_dividend"] = None
    return {
        "strategy": strategy,
        "buy_hold": buy_hold,
        "start": pd.Timestamp(legs["entry_date"].iloc[0]).date().isoformat(),
        "end": pd.Timestamp(legs["exit_date"].iloc[-1]).date().isoformat(),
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
                "strategy": float(np.prod(1.0 + group["net_ret"].to_numpy()) - 1.0),
                "buy_hold": float(np.prod(1.0 + group["bh_net"].to_numpy()) - 1.0),
                "time_in_market": float(group["position"].mean()),
            }
        )
    return rows


def equity_curve(legs: pd.DataFrame) -> list[dict]:
    """Wealth of 1 and drawdown, marked at each leg's exit."""
    if legs.empty:
        return []
    strategy = np.cumprod(1.0 + legs["net_ret"].to_numpy(dtype=float))
    buy_hold = np.cumprod(1.0 + legs["bh_net"].to_numpy(dtype=float))
    strat_dd = strategy / np.maximum.accumulate(strategy) - 1.0
    bh_dd = buy_hold / np.maximum.accumulate(buy_hold) - 1.0
    rows: list[dict] = []
    for i, exit_date in enumerate(legs["exit_date"]):
        rows.append(
            {
                "date": pd.Timestamp(exit_date).date().isoformat(),
                "strategy": float(strategy[i]),
                "buy_hold": float(buy_hold[i]),
                "strategy_dd": float(strat_dd[i]),
                "buy_hold_dd": float(bh_dd[i]),
            }
        )
    return rows
