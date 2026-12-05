"""Monthly Supertrend book.

Buy at the next month's open after a month closes above Supertrend(3, 1).
Sell at the next month's open after a month closes below it. A name under
``min_close`` (₹20) is not bought. A name already held is sold only by the
Supertrend cross, even if the price later falls under ₹20.

The line is the Chartink / Kivanc Supertrend: ATR period 3, multiplier 1.
Fills are the next month's open. A close is never both the signal and the fill.
"""

from __future__ import annotations

import re
from typing import Any

import numpy as np
import pandas as pd

from quant.indicators.supertrend import supertrend

PERIOD = 3
MULTIPLIER = 1.0
MIN_CLOSE = 20.0
# Month-open versus the prior month's close. A 50% overnight gap on an
# adjacent pair of monthly bars is a corporate-action break, not a fill.
MAX_OVERNIGHT_GAP = 0.50
# Same-bar close versus open. An 8x month is a placeholder print.
MAX_INTRABAR_RATIO = 8.0
ADJACENT_DAYS = (25, 40)

# Delivery bps from daily_discovery.costs, without the flat rupee brokerage.
# Buy: exchange 0.32 + stamp 0.30 + SEBI 0.10 + 18% GST on exchange and SEBI + 5 bps slip.
# Sell: exchange 0.32 + SEBI 0.10 + STT 10 + GST + 5 bps slip.
_GST = 0.18 * (0.32 + 0.10)
BUY_BPS = 0.32 + 0.30 + 0.10 + _GST + 5.0
SELL_BPS = 0.32 + 0.10 + 10.0 + _GST + 5.0

BENCHMARK = "NIFTYBEES"

# Names the product regex also matches, and that are operating companies.
_STOCK_WHITELIST = frozenset({"GOLDIAM", "GOLDTECH", "JETFREIGHT", "PNBGILTS", "SKYGOLD"})
_NON_STOCK = re.compile(
    r"BEES|ETF|IETF|NIFTY|SENSEX|LIQUID|GSEC|GILT|GOLD|SILVER|LOWVOL|"
    r"MOMENT|MAFANG|MON100|CPSE|BBETF|EBBETF|^NETF$|^ALPHA$"
)


def is_non_stock(symbol: str) -> bool:
    sym = str(symbol).upper()
    if sym in _STOCK_WHITELIST:
        return False
    return _NON_STOCK.search(sym) is not None


def position_from_line(close: np.ndarray, line: np.ndarray, min_close: float) -> np.ndarray:
    """True on bar i means: be long from the next bar's open.

    Enter only when the close is strictly above the line and at least
    ``min_close``. Exit when the close is strictly below the line. A close
    equal to the line keeps the previous state. A missing line is flat.
    """
    close = np.asarray(close, dtype=float)
    line = np.asarray(line, dtype=float)
    hold_next = np.zeros(len(close), dtype=bool)
    in_pos = False
    for i in range(len(close)):
        if not np.isfinite(line[i]) or not np.isfinite(close[i]):
            in_pos = False
        elif in_pos:
            if close[i] < line[i]:
                in_pos = False
        elif close[i] > line[i] and close[i] >= min_close:
            in_pos = True
        hold_next[i] = in_pos
    return hold_next


def _normalize(monthly: pd.DataFrame) -> pd.DataFrame:
    cols = {c.lower(): c for c in monthly.columns}
    need = ["date", "symbol", "open", "high", "low", "close"]
    missing = [c for c in need if c not in cols]
    if missing:
        raise ValueError(f"Monthly frame is missing {missing}")
    df = pd.DataFrame(
        {
            "Date": pd.to_datetime(monthly[cols["date"]]),
            "Symbol": monthly[cols["symbol"]].astype(str).str.upper().str.strip(),
            "Open": pd.to_numeric(monthly[cols["open"]], errors="coerce"),
            "High": pd.to_numeric(monthly[cols["high"]], errors="coerce"),
            "Low": pd.to_numeric(monthly[cols["low"]], errors="coerce"),
            "Close": pd.to_numeric(monthly[cols["close"]], errors="coerce"),
        }
    )
    df = df.dropna(subset=["Date", "Symbol"])
    df = df.drop_duplicates(["Symbol", "Date"], keep="last")
    return df.sort_values(["Symbol", "Date"]).reset_index(drop=True)


def add_open_to_open_returns(df: pd.DataFrame) -> pd.DataFrame:
    """Return from this month's open to the next month's open.

    The return is NaN when the two bars are not adjacent months, when either
    open is a non-positive print, when the overnight gap at either end exceeds
    ``MAX_OVERNIGHT_GAP``, or when the bar's own close/open ratio exceeds
    ``MAX_INTRABAR_RATIO``.
    """
    out = df.copy()
    g = out.groupby("Symbol", sort=False)
    out["next_open"] = g["Open"].shift(-1)
    out["next_date"] = g["Date"].shift(-1)
    out["prev_close"] = g["Close"].shift(1)
    out["prev_date"] = g["Date"].shift(1)

    next_days = (out["next_date"] - out["Date"]).dt.days
    prev_days = (out["Date"] - out["prev_date"]).dt.days
    entry_gap = out["Open"] / out["prev_close"]
    exit_gap = out["next_open"] / out["Close"]
    bar_ratio = out["Close"] / out["Open"]
    lo, hi = 1.0 - MAX_OVERNIGHT_GAP, 1.0 + MAX_OVERNIGHT_GAP
    entry_ok = (
        out["prev_close"].gt(0)
        & prev_days.between(*ADJACENT_DAYS)
        & entry_gap.between(lo, hi)
        & out["Open"].gt(0)
    )
    exit_ok = (
        out["next_open"].gt(0)
        & next_days.between(*ADJACENT_DAYS)
        & exit_gap.between(lo, hi)
        & out["Close"].gt(0)
    )
    bar_ok = bar_ratio.between(1.0 / MAX_INTRABAR_RATIO, MAX_INTRABAR_RATIO)
    valid = entry_ok & exit_ok & bar_ok
    out["ret"] = np.where(valid, out["next_open"] / out["Open"] - 1.0, np.nan)
    return out


def attach_signals(df: pd.DataFrame, min_close: float = MIN_CLOSE) -> pd.DataFrame:
    """Add Supertrend line, ``hold_next`` and ``hold`` for each symbol.

    ``hold`` is the previous bar's decision, and only when that bar is the
    previous calendar month. The position therefore cannot jump a hole in the
    history.
    """
    out = df.copy()
    hold_next = np.zeros(len(out), dtype=bool)
    line = np.full(len(out), np.nan)
    high = out["High"].to_numpy(dtype=float)
    low = out["Low"].to_numpy(dtype=float)
    close = out["Close"].to_numpy(dtype=float)
    symbols = out["Symbol"].to_numpy()
    if len(out) == 0:
        out["line"] = line
        out["hold_next"] = hold_next
        out["hold"] = hold_next
        return out

    breaks = np.flatnonzero(symbols[1:] != symbols[:-1]) + 1
    starts = np.r_[0, breaks]
    ends = np.r_[breaks, len(out)]
    for start, end in zip(starts, ends):
        st, _trend = supertrend(high[start:end], low[start:end], close[start:end], PERIOD, MULTIPLIER)
        line[start:end] = st
        hold_next[start:end] = position_from_line(close[start:end], st, min_close)

    out["line"] = line
    out["hold_next"] = hold_next
    shifted = out.groupby("Symbol", sort=False)["hold_next"].shift(1)
    shifted = shifted.fillna(False).astype(bool)
    prev_days = (out["Date"] - out.groupby("Symbol", sort=False)["Date"].shift(1)).dt.days
    out["hold"] = shifted.to_numpy() & prev_days.between(*ADJACENT_DAYS).fillna(False).to_numpy()
    return out


def build_frames(
    monthly: pd.DataFrame,
    *,
    min_close: float = MIN_CLOSE,
) -> tuple[pd.DataFrame, pd.Series, dict[str, Any]]:
    """Stock book with signals, NIFTYBEES open-to-open returns, and coverage."""
    raw = _normalize(monthly)
    priced = add_open_to_open_returns(raw)
    nifty = priced.loc[priced["Symbol"] == BENCHMARK, ["Date", "ret"]].drop_duplicates("Date")
    nifty_ret = nifty.set_index("Date")["ret"].sort_index()

    symbols = pd.Index(priced["Symbol"].unique())
    dropped = sorted(s for s in symbols if s != BENCHMARK and is_non_stock(s))
    stocks = priced.loc[~priced["Symbol"].isin(dropped) & (priced["Symbol"] != BENCHMARK)].copy()
    stocks = attach_signals(stocks, min_close)
    meta = {
        "n_symbols_raw": int(symbols.size),
        "n_non_stocks": len(dropped),
        "non_stocks": dropped,
        "n_stocks": int(stocks["Symbol"].nunique()),
        "n_return_rows": int(len(stocks)),
        "n_valid_returns": int(stocks["ret"].notna().sum()),
        "n_rejected_returns": int(stocks["ret"].isna().sum()),
        "min_close": min_close,
        "period": PERIOD,
        "multiplier": MULTIPLIER,
    }
    return stocks, nifty_ret, meta


def _performance(dates: pd.DatetimeIndex, rets: np.ndarray) -> dict[str, Any]:
    if len(rets) == 0 or not np.isfinite(rets).any():
        return {
            "cagr": None,
            "max_drawdown": None,
            "sharpe": None,
            "total_return": None,
            "n_months": 0,
            "win_months": None,
            "avg_month": None,
        }
    r = np.asarray(rets, dtype=float)
    eq = np.cumprod(1.0 + r)
    peak = np.maximum.accumulate(eq)
    dd = float(np.min(eq / peak - 1.0))
    start = pd.Timestamp(dates[0])
    end = pd.Timestamp(dates[-1]) + pd.DateOffset(months=1)
    years = max((end - start).days / 365.25, 1.0 / 12.0)
    total = float(eq[-1] - 1.0)
    cagr = float(eq[-1] ** (1.0 / years) - 1.0) if eq[-1] > 0 else None
    sharpe = None
    if len(r) > 2 and float(np.std(r, ddof=1)) > 0:
        sharpe = float(np.mean(r) / np.std(r, ddof=1) * np.sqrt(12.0))
    return {
        "cagr": cagr,
        "max_drawdown": dd,
        "sharpe": sharpe,
        "total_return": total,
        "n_months": int(len(r)),
        "win_months": float(np.mean(r > 0)),
        "avg_month": float(np.mean(r)),
        "final_multiple": float(eq[-1]),
    }


def compile_book(
    stocks: pd.DataFrame,
    nifty_ret: pd.Series,
    *,
    min_close: float = MIN_CLOSE,
    buy_bps: float = BUY_BPS,
    sell_bps: float = SELL_BPS,
) -> dict[str, Any]:
    """Equal-weight the names that are long, rebalanced at each month open.

    Gross return is the mean open-to-open return of names with ``hold`` and a
    valid fill. Cost is charged on the weight change: buys at ``buy_bps``,
    sells at ``sell_bps``. The book is liquidated at the last mark, so the
    final sell is included. Cash earns nothing.

    The non-penny benchmark owns every stock whose prior close is at least
    ``min_close``, with no Supertrend filter and no costs. NIFTYBEES is the
    price path of the ETF, also without an extra cost.
    """
    buy = buy_bps / 10_000.0
    sell = sell_bps / 10_000.0
    frame = stocks.sort_values(["Date", "Symbol"])
    prev: dict[str, float] = {}
    rows: list[dict[str, Any]] = []

    for dt, g in frame.groupby("Date", sort=True):
        active = g.loc[g["hold"].to_numpy() & g["ret"].notna().to_numpy()]
        n = int(len(active))
        target = {sym: 1.0 / n for sym in active["Symbol"]} if n else {}
        buy_frac = 0.0
        sell_frac = 0.0
        for sym in set(prev) | set(target):
            delta = target.get(sym, 0.0) - prev.get(sym, 0.0)
            if delta > 0:
                buy_frac += delta
            elif delta < 0:
                sell_frac -= delta
        gross = float(active["ret"].mean()) if n else 0.0
        cost = buy_frac * buy + sell_frac * sell
        nonpenny = g.loc[g["prev_close"].ge(min_close).to_numpy() & g["ret"].notna().to_numpy()]
        ew = float(nonpenny["ret"].mean()) if len(nonpenny) else np.nan
        rows.append(
            {
                "Date": pd.Timestamp(dt),
                "gross": gross,
                "cost": cost,
                "net": gross - cost,
                "n_held": n,
                "n_nonpenny": int(len(nonpenny)),
                "ew_nonpenny": ew,
                "buy_frac": buy_frac,
                "sell_frac": sell_frac,
            }
        )
        prev = target

    monthly = pd.DataFrame(rows)
    if monthly.empty:
        return {"monthly": monthly, "trades": pd.DataFrame(), "summary": {}}

    # The last row's return already marks the book at the next open. Sell there.
    terminal = sell if float(monthly["n_held"].iloc[-1]) > 0 else 0.0
    monthly.loc[monthly.index[-1], "cost"] = float(monthly["cost"].iloc[-1]) + terminal
    monthly.loc[monthly.index[-1], "net"] = float(monthly["net"].iloc[-1]) - terminal

    nifty = nifty_ret.reindex(monthly["Date"]).astype(float)
    monthly["nifty"] = nifty.to_numpy()

    dates = pd.DatetimeIndex(monthly["Date"])
    gross_stats = _performance(dates, monthly["gross"].to_numpy())
    net_stats = _performance(dates, monthly["net"].to_numpy())
    both = monthly["nifty"].notna()
    overlap_dates = pd.DatetimeIndex(monthly.loc[both, "Date"])
    nifty_stats = _performance(overlap_dates, monthly.loc[both, "nifty"].to_numpy())
    net_overlap = _performance(overlap_dates, monthly.loc[both, "net"].to_numpy())
    ew_ok = monthly["ew_nonpenny"].notna()
    ew_stats = _performance(
        pd.DatetimeIndex(monthly.loc[ew_ok, "Date"]),
        monthly.loc[ew_ok, "ew_nonpenny"].to_numpy(),
    )

    trades = _trades(stocks, buy, sell)
    closed = trades.loc[~trades["open_at_end"]] if not trades.empty else trades
    summary = {
        "gross": gross_stats,
        "net": net_stats,
        "nifty": nifty_stats,
        "net_on_nifty_overlap": net_overlap,
        "ew_nonpenny": ew_stats,
        "avg_names": float(monthly["n_held"].mean()),
        "median_names": float(monthly["n_held"].median()),
        "max_names": int(monthly["n_held"].max()),
        "avg_turnover": float(monthly["buy_frac"].mean()),
        "months_in_cash": int((monthly["n_held"] == 0).sum()),
        "n_trades": int(len(closed)),
        "n_open_at_end": int(trades["open_at_end"].sum()) if not trades.empty else 0,
        "trade_win_rate": float((closed["net"] > 0).mean()) if len(closed) else None,
        "trade_median": float(closed["net"].median()) if len(closed) else None,
        "trade_mean": float(closed["net"].mean()) if len(closed) else None,
        "avg_hold_months": float(closed["months"].mean()) if len(closed) else None,
        "median_hold_months": float(closed["months"].median()) if len(closed) else None,
        "profit_factor": _profit_factor(closed["net"]) if len(closed) else None,
    }
    summary["windows"] = {
        "through_2015": _window(monthly, None, "2015-12-31"),
        "2016_2019": _window(monthly, "2016-01-01", "2019-12-31"),
        "from_2020": _window(monthly, "2020-01-01", None),
    }
    summary["years"] = _years(monthly)
    return {"monthly": monthly, "trades": trades, "summary": summary}


def _profit_factor(rets: pd.Series) -> float | None:
    gains = float(rets[rets > 0].sum())
    losses = float(-rets[rets < 0].sum())
    if losses <= 0:
        return None
    return gains / losses


def _window(monthly: pd.DataFrame, start: str | None, end: str | None) -> dict[str, Any]:
    m = monthly
    if start is not None:
        m = m.loc[m["Date"] >= pd.Timestamp(start)]
    if end is not None:
        m = m.loc[m["Date"] <= pd.Timestamp(end)]
    if m.empty:
        return {}
    dates = pd.DatetimeIndex(m["Date"])
    out = {
        "net": _performance(dates, m["net"].to_numpy()),
        "gross": _performance(dates, m["gross"].to_numpy()),
    }
    both = m["nifty"].notna()
    if both.any():
        d = pd.DatetimeIndex(m.loc[both, "Date"])
        out["nifty"] = _performance(d, m.loc[both, "nifty"].to_numpy())
        out["net_on_nifty_overlap"] = _performance(d, m.loc[both, "net"].to_numpy())
    return out


def _years(monthly: pd.DataFrame) -> list[dict[str, Any]]:
    tmp = monthly.copy()
    tmp["year"] = tmp["Date"].dt.year
    rows = []
    for year, g in tmp.groupby("year"):
        net = float(np.prod(1.0 + g["net"].to_numpy()) - 1.0)
        gross = float(np.prod(1.0 + g["gross"].to_numpy()) - 1.0)
        nifty_r = g["nifty"].to_numpy(dtype=float)
        nifty = float(np.prod(1.0 + nifty_r[np.isfinite(nifty_r)]) - 1.0) if np.isfinite(nifty_r).any() else None
        rows.append(
            {
                "year": int(year),
                "net": net,
                "gross": gross,
                "nifty": nifty,
                "avg_names": float(g["n_held"].mean()),
                "n_months": int(len(g)),
            }
        )
    return rows


def _trades(stocks: pd.DataFrame, buy: float, sell: float) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    use = stocks.sort_values(["Symbol", "Date"])
    for sym, g in use.groupby("Symbol", sort=False):
        in_trade = False
        acc = 1.0
        months = 0
        entry = None
        last = None
        for rec in g.itertuples(index=False):
            can = bool(rec.hold) and rec.ret == rec.ret  # finite, rejects NaN
            if can:
                if not in_trade:
                    in_trade = True
                    acc = 1.0
                    months = 0
                    entry = rec.Date
                acc *= 1.0 + float(rec.ret)
                months += 1
                last = rec.Date
            elif in_trade:
                rows.append(_trade_row(sym, entry, last, acc, months, buy, sell, False))
                in_trade = False
        if in_trade:
            rows.append(_trade_row(sym, entry, last, acc, months, buy, sell, True))
    if not rows:
        return pd.DataFrame(
            columns=["symbol", "entry", "exit", "months", "gross", "net", "open_at_end"]
        )
    return pd.DataFrame(rows)


def _trade_row(sym, entry, exit_, acc, months, buy, sell, open_at_end) -> dict[str, Any]:
    gross = acc - 1.0
    # Entry pays buy bps on notional. Exit pays sell bps on the sale proceeds.
    net = acc * (1.0 - sell) / (1.0 + buy) - 1.0
    return {
        "symbol": sym,
        "entry": entry,
        "exit": exit_,
        "months": months,
        "gross": gross,
        "net": net,
        "open_at_end": open_at_end,
    }


def live_longs(stocks: pd.DataFrame) -> pd.DataFrame:
    """Names the latest close would hold into the following month's open."""
    if stocks.empty:
        return stocks
    last = stocks["Date"].max()
    live = stocks.loc[(stocks["Date"] == last) & stocks["hold_next"], ["Date", "Symbol", "Close", "line"]]
    return live.sort_values("Symbol").reset_index(drop=True)


def run_supertrend_monthly(
    monthly: pd.DataFrame,
    *,
    min_close: float = MIN_CLOSE,
) -> dict[str, Any]:
    stocks, nifty_ret, meta = build_frames(monthly, min_close=min_close)
    result = compile_book(stocks, nifty_ret, min_close=min_close)
    result["meta"] = meta
    result["live"] = live_longs(stocks)
    return result
