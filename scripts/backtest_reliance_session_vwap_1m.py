#!/usr/bin/env python3
"""Backtest RELIANCE dual-sleeve 1m session-VWAP strategy by calendar month."""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

_REPO = Path(__file__).resolve().parents[1]
_SRC = _REPO / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from quant.research.explosive_research import transaction_cost  # noqa: E402

MCP_DEFAULT = "https://mcp.marketsenseanalytics.com"

# Strategy params (Oct-2026 tuned)
SLEEVE_A_STOP_PCT = 0.006
SLEEVE_B_DEV = 0.0035
SLEEVE_B_STOP_PCT = 0.0035


def fetch_minute_bars(mcp_url: str, symbol: str, limit: int = 100_000) -> pd.DataFrame:
    url = f"{mcp_url.rstrip('/')}/api/minute/{symbol}?limit={limit}"
    req = urllib.request.Request(url, headers={"User-Agent": "quant-research/1.0"})
    with urllib.request.urlopen(req, timeout=300) as resp:
        payload = json.load(resp)
    bars = payload.get("bars") or []
    if not bars:
        raise SystemExit(f"No minute bars for {symbol}: {payload}")
    df = pd.DataFrame(bars)
    df["datetime"] = pd.to_datetime(df["datetime"], utc=True).dt.tz_convert("Asia/Kolkata")
    df = df.sort_values("datetime").reset_index(drop=True)
    df["session_date"] = df["datetime"].dt.date
    df["month"] = df["datetime"].dt.to_period("M").astype(str)
    tp = (df["high"] + df["low"] + df["close"]) / 3
    df["_pv"] = tp * df["volume"]
    g = df.groupby("session_date", sort=False)
    df["vwap"] = g["_pv"].cumsum() / g["volume"].cumsum()
    return df.drop(columns="_pv")


def _trade_cost_pct_on_margin(leverage: float, margin: float = 100_000.0, slip_bps: float = 2.0) -> float:
    """Round-trip cost as fraction of margin (not price)."""
    notional = margin * leverage
    cfg_buy = {
        "costs": {
            "brokerage_bps": 0,
            "stt_bps": 0,
            "exchange_bps": 0.32,
            "stamp_bps": 0.3,
            "sebi_bps": 0.1,
            "gst_rate": 0.18,
            "slippage_bps": 0,
        }
    }
    cfg_sell = {
        "costs": {
            "brokerage_bps": 0,
            "stt_bps": 2.5,
            "exchange_bps": 0.32,
            "stamp_bps": 0,
            "sebi_bps": 0.1,
            "gst_rate": 0.18,
            "slippage_bps": 0,
        }
    }
    c = transaction_cost(notional, "BUY", cfg_buy) + transaction_cost(notional, "SELL", cfg_sell)
    c += 40.0  # ₹20 × 2
    c += notional * slip_bps / 10_000 * 2
    return c / margin


def sleeve_a_trades(day: pd.DataFrame) -> list[float]:
    """First-hour low breakdown short; gross returns on price (decimal)."""
    day = day.sort_values("datetime")
    h1 = day[day["datetime"].dt.time <= pd.Timestamp("10:29").time()]
    if len(h1) < 25:
        return []
    fh_lo = float(h1["low"].min())
    entry_t = pd.Timestamp("10:30").time()
    exit_cap = pd.Timestamp("14:30").time()
    flat_t = pd.Timestamp("15:15").time()
    gross: list[float] = []
    for i, r in day.iterrows():
        t = r["datetime"].time()
        if t < entry_t or t > exit_cap:
            continue
        if float(r["close"]) < fh_lo:
            entry = float(r["close"])
            stop = entry * (1 + SLEEVE_A_STOP_PCT)
            for _, r2 in day.loc[i:].iterrows():
                if float(r2["high"]) >= stop:
                    gross.append((entry - stop) / entry)
                    break
                if r2["datetime"].time() >= flat_t:
                    gross.append((entry - float(r2["close"])) / entry)
                    break
            else:
                gross.append((entry - float(day.iloc[-1]["close"])) / entry)
            break
    return gross


def sleeve_b_trades(day: pd.DataFrame) -> list[float]:
    day = day.sort_values("datetime")
    at_1415 = pd.Timestamp("14:15").time()
    rows = day[day["datetime"].dt.time == at_1415]
    if rows.empty:
        return []
    r = rows.iloc[0]
    dev = (float(r["close"]) - float(r["vwap"])) / float(r["vwap"])
    if abs(dev) < SLEEVE_B_DEV:
        return []
    entry = float(r["close"])
    stop = entry * (1 + SLEEVE_B_STOP_PCT if dev > 0 else 1 - SLEEVE_B_STOP_PCT)
    tar = float(r["vwap"])
    flat_t = pd.Timestamp("15:20").time()
    gross: list[float] = []
    idx = r.name
    if dev > 0:
        for _, r2 in day.loc[idx:].iterrows():
            if float(r2["high"]) >= stop:
                gross.append((entry - stop) / entry)
                return gross
            if float(r2["low"]) <= tar:
                gross.append((entry - tar) / entry)
                return gross
            if r2["datetime"].time() >= flat_t:
                gross.append((entry - float(r2["close"])) / entry)
                return gross
    else:
        for _, r2 in day.loc[idx:].iterrows():
            if float(r2["low"]) <= stop:
                gross.append((stop - entry) / entry)
                return gross
            if float(r2["high"]) >= tar:
                gross.append((tar - entry) / entry)
                return gross
            if r2["datetime"].time() >= flat_t:
                gross.append((float(r2["close"]) - entry) / entry)
                return gross
    return gross


def net_on_margin(gross_dec: float, leverage: float, cost_pct_margin: float) -> float:
    return (gross_dec * leverage - cost_pct_margin) * 100


def backtest_frame(
    df: pd.DataFrame,
    *,
    leverage: float = 1.0,
    slip_bps: float = 2.0,
    sleeve: str = "both",
) -> pd.DataFrame:
    cost = _trade_cost_pct_on_margin(leverage, slip_bps=slip_bps)
    rows: list[dict] = []
    for session_date, day in df.groupby("session_date"):
        month = pd.Timestamp(session_date).strftime("%Y-%m")
        legs: list[tuple[str, float]] = []
        if sleeve in ("both", "A"):
            for g in sleeve_a_trades(day):
                legs.append(("A", g))
        if sleeve in ("both", "B"):
            for g in sleeve_b_trades(day):
                legs.append(("B", g))
        for leg, gross in legs:
            rows.append(
                {
                    "month": month,
                    "session_date": session_date,
                    "leg": leg,
                    "gross_pct": gross * 100,
                    "net_margin_pct": net_on_margin(gross, leverage, cost),
                }
            )
    return pd.DataFrame(rows)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--symbol", default="RELIANCE")
    p.add_argument("--mcp", default=MCP_DEFAULT)
    p.add_argument("--year", type=int, default=2026)
    p.add_argument("--leverage", type=float, default=5.0, help="MIS leverage on margin")
    p.add_argument("--slip-bps", type=float, default=2.0)
    p.add_argument("--sleeve", choices=("both", "A", "B"), default="both")
    args = p.parse_args()

    df = fetch_minute_bars(args.mcp, args.symbol)
    year_prefix = f"{args.year}-"
    df = df[df["month"].str.startswith(year_prefix)].copy()

    trades = backtest_frame(df, leverage=args.leverage, slip_bps=args.slip_bps, sleeve=args.sleeve)
    if trades.empty:
        print(f"No trades in {args.year}")
        return

    print(
        f"{args.symbol} session-VWAP 1m | year={args.year} sleeve={args.sleeve} "
        f"leverage={args.leverage}x slip={args.slip_bps}bps/leg\n"
    )

    by_month = (
        trades.groupby("month")
        .agg(
            n=("net_margin_pct", "count"),
            total_margin_pct=("net_margin_pct", "sum"),
            avg=("net_margin_pct", "mean"),
            wr=("net_margin_pct", lambda s: (s > 0).mean()),
        )
        .reset_index()
    )
    print(by_month.to_string(index=False, formatters={"wr": lambda x: f"{x:.1%}"}))

    total = float(trades["net_margin_pct"].sum())
    wr = float((trades["net_margin_pct"] > 0).mean())
    print(f"\nFull year {args.year}: trades={len(trades)} total_margin%={total:.2f} wr={wr:.1%}")

    for leg in sorted(trades["leg"].unique()):
        sub = trades[trades["leg"] == leg]
        print(
            f"  Leg {leg}: n={len(sub)} total%={sub['net_margin_pct'].sum():.2f} "
            f"wr={(sub['net_margin_pct'] > 0).mean():.1%}"
        )

    # BH by month for context
    daily = df.groupby(["month", "session_date"]).agg(o=("open", "first"), c=("close", "last"))
    bh = daily.groupby("month").apply(lambda g: (g["c"].iloc[-1] / g["o"].iloc[0] - 1) * 100)
    print("\nUnderlying buy-hold by month (first open -> last close) %:")
    for m, v in bh.items():
        flag = "+" if by_month.loc[by_month["month"] == m, "total_margin_pct"].iloc[0] > 0 else " "
        print(f"  {flag} {m}: BH {v:+.2f}%")


if __name__ == "__main__":
    main()