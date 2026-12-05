#!/usr/bin/env python3
"""Fixed weak-morning 1m strategy across a symbol panel (H1/H2 2026)."""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from datetime import date
from pathlib import Path

import pandas as pd

_REPO = Path(__file__).resolve().parents[1]
_SRC = _REPO / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from quant.research.reliance_intraday_robust import backtest_strategy  # noqa: E402
from scripts.walkforward_reliance_1m_robust import (  # noqa: E402
    FIXED_WEAK_MORNING,
    TEST_START,
    TRAIN_END,
    cost_on_margin,
    summary,
)

MCP_DEFAULT = "https://mcp.marketsenseanalytics.com"

DEFAULT_PANEL = [
    "RELIANCE",
    "HDFCBANK",
    "ICICIBANK",
    "SBIN",
    "TCS",
    "INFY",
    "ITC",
    "HINDUNILVR",
    "BHARTIARTL",
    "TATASTEEL",
    "MARUTI",
    "KOTAKBANK",
    "LT",
]


def load_bars(mcp: str, symbol: str) -> pd.DataFrame:
    url = f"{mcp.rstrip('/')}/api/minute/{symbol}?limit=120000"
    req = urllib.request.Request(url, headers={"User-Agent": "quant-research/1.0"})
    with urllib.request.urlopen(req, timeout=300) as resp:
        bars = json.load(resp).get("bars") or []
    if not bars:
        return pd.DataFrame()
    df = pd.DataFrame(bars)
    df["datetime"] = pd.to_datetime(df["datetime"], utc=True).dt.tz_convert("Asia/Kolkata")
    df = df.sort_values("datetime").reset_index(drop=True)
    df["session_date"] = pd.to_datetime(df["datetime"]).dt.date
    return df


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--mcp", default=MCP_DEFAULT)
    p.add_argument("--leverage", type=float, default=4.0)
    p.add_argument("--slip-bps", type=float, default=3.0)
    p.add_argument(
        "--symbols",
        nargs="*",
        default=DEFAULT_PANEL,
        help="NSE symbols (default: 12-core + RELIANCE)",
    )
    args = p.parse_args()

    cost_m = cost_on_margin(args.leverage, args.slip_bps)
    rows: list[dict] = []

    for sym in args.symbols:
        df = load_bars(args.mcp, sym)
        if df.empty:
            rows.append({"symbol": sym, "status": "no_data"})
            continue
        df = df[df["session_date"] >= date(2026, 1, 1)]
        tr = backtest_strategy(df, "weak_morning_break", date_end=TRAIN_END, **FIXED_WEAK_MORNING)
        te = backtest_strategy(df, "weak_morning_break", date_start=TEST_START, **FIXED_WEAK_MORNING)
        tf = backtest_strategy(df, "weak_morning_break", **FIXED_WEAK_MORNING)
        sh = summary(sym, tf, args.leverage, cost_m)
        rh = summary(sym, tr, args.leverage, cost_m)
        oh = summary(sym, te, args.leverage, cost_m)
        pass_a = oh["total"] > 0 and rh["total"] > 0 and oh["n"] >= 8
        rows.append(
            {
                "symbol": sym,
                "status": "ok",
                "h1_n": rh["n"],
                "h1_pct": rh["total"],
                "h1_wr": rh["wr"],
                "h2_n": oh["n"],
                "h2_pct": oh["total"],
                "h2_wr": oh["wr"],
                "full_n": sh["n"],
                "full_pct": sh["total"],
                "full_wr": sh["wr"],
                "h1_h2_pass": pass_a,
            }
        )

    out = pd.DataFrame(rows)
    ok = out[out["status"] == "ok"].copy()
    print(
        f"Fixed weak_morning_break | 2026 | {args.leverage}x MIS | {args.slip_bps}bps/leg\n"
    )
    if ok.empty:
        print(out)
        return

    fmt = ok.copy()
    for c in ("h1_pct", "h2_pct", "full_pct", "h1_wr", "h2_wr", "full_wr"):
        if c.endswith("_wr"):
            fmt[c] = fmt[c].map(lambda x: f"{x:.1%}")
        else:
            fmt[c] = fmt[c].map(lambda x: f"{x:+.2f}")

    print(
        fmt[
            [
                "symbol",
                "h1_n",
                "h1_pct",
                "h2_n",
                "h2_pct",
                "full_n",
                "full_pct",
                "full_wr",
                "h1_h2_pass",
            ]
        ].to_string(index=False)
    )

    passed = int(ok["h1_h2_pass"].sum())
    full_pos = int((ok["full_pct"] > 0).sum())
    agg_h1 = float(ok["h1_pct"].sum())
    agg_h2 = float(ok["h2_pct"].sum())
    agg_full = float(ok["full_pct"].sum())
    print(f"\nPanel: {len(ok)} symbols | H1+H2 both + & n>=8: {passed}/{len(ok)}")
    print(f"Full-year positive: {full_pos}/{len(ok)}")
    print(f"Sum of per-symbol margin% (not compounded): H1 {agg_h1:+.1f} H2 {agg_h2:+.1f} FULL {agg_full:+.1f}")
    print(f"Verdict: {'ROBUST' if passed >= 7 else 'MARGINAL' if passed >= 4 else 'WEAK'} (threshold 7/12)")


if __name__ == "__main__":
    main()