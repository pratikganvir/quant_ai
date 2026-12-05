#!/usr/bin/env python3
"""Backtest monthly Supertrend(3, 1) on the cached NSE panel.

Buy the next month's open after a close above the line. Sell the next month's
open after a close below it. Skip a new buy when the signal close is under ₹20.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO / "src"))

from quant.research.supertrend_monthly import (  # noqa: E402
    BUY_BPS,
    MIN_CLOSE,
    MULTIPLIER,
    PERIOD,
    SELL_BPS,
    run_supertrend_monthly,
)

CACHE = _REPO / "data" / "cache" / "full_universe_monthly.parquet"
OUT = _REPO / "research" / "reports" / "supertrend_3_1_monthly.json"


def _pct(x: float | None) -> str:
    if x is None:
        return "n/a"
    return f"{100.0 * x:.2f}%"


def main() -> None:
    if not CACHE.is_file():
        raise SystemExit(f"Missing monthly panel at {CACHE}")
    panel = pd.read_parquet(CACHE)
    print(
        f"Supertrend({PERIOD:g}, {MULTIPLIER:g}) monthly. "
        f"Next-open fills. New buys only if close >= ₹{MIN_CLOSE:.0f}."
    )
    print(f"Costs: buy {BUY_BPS:.2f} bps, sell {SELL_BPS:.2f} bps, on weight changes.")
    result = run_supertrend_monthly(panel, min_close=MIN_CLOSE)
    meta = result["meta"]
    summary = result["summary"]
    print(
        f"Panel: {meta['n_symbols_raw']} symbols, "
        f"{meta['n_non_stocks']} non-stocks set aside, "
        f"{meta['n_stocks']} stocks. "
        f"Valid open-to-open months {meta['n_valid_returns']:,} "
        f"(rejected {meta['n_rejected_returns']:,})."
    )
    net = summary["net"]
    gross = summary["gross"]
    nifty = summary["nifty"]
    overlap = summary["net_on_nifty_overlap"]
    ew = summary["ew_nonpenny"]
    print("\nEqual-weight book of every name that is long")
    print(f"  Gross CAGR {_pct(gross['cagr'])}   max DD {_pct(gross['max_drawdown'])}")
    print(
        f"  Net   CAGR {_pct(net['cagr'])}   max DD {_pct(net['max_drawdown'])}   "
        f"Sharpe {net['sharpe']:.2f}"
    )
    print(
        f"  Total net {_pct(net['total_return'])} over {net['n_months']} months. "
        f"Up months {_pct(net['win_months'])}."
    )
    print(
        f"  Names held: avg {summary['avg_names']:.0f}, "
        f"median {summary['median_names']:.0f}, max {summary['max_names']}. "
        f"Avg one-way turnover {_pct(summary['avg_turnover'])} of the book."
    )
    print(
        f"\nNIFTYBEES over the same months it has a bar: CAGR {_pct(nifty['cagr'])}  "
        f"max DD {_pct(nifty['max_drawdown'])}"
    )
    print(
        f"Strategy net on that overlap: CAGR {_pct(overlap['cagr'])}  "
        f"max DD {_pct(overlap['max_drawdown'])}"
    )
    print(
        f"Equal-weight non-penny stocks, no Supertrend, gross: "
        f"CAGR {_pct(ew['cagr'])}  max DD {_pct(ew['max_drawdown'])}"
    )
    print(
        f"\nClosed trades {summary['n_trades']:,}. "
        f"Win rate {_pct(summary['trade_win_rate'])}. "
        f"Median trade {_pct(summary['trade_median'])}. "
        f"Mean trade {_pct(summary['trade_mean'])}. "
        f"Profit factor {summary['profit_factor']:.2f}. "
        f"Avg hold {summary['avg_hold_months']:.1f} months."
    )
    print(f"Still marked open at the last fill: {summary['n_open_at_end']}.")
    live = result["live"]
    if not live.empty:
        print(
            f"Latest close ({pd.Timestamp(live['Date'].iloc[0]).date()}) "
            f"would hold {len(live)} names into the next open. That fill is not in the returns."
        )
    print("\nCalendar years, net of costs")
    print(f"{'year':>6} {'net':>8} {'gross':>8} {'nifty':>8} {'names':>7}")
    for row in summary["years"]:
        nifty_txt = _pct(row["nifty"]) if row["nifty"] is not None else "n/a"
        print(
            f"{row['year']:6d} {_pct(row['net']):>8} {_pct(row['gross']):>8} "
            f"{nifty_txt:>8} {row['avg_names']:7.0f}"
        )
    print("\nFixed rule, three windows")
    for name, window in summary["windows"].items():
        n = window.get("net") or {}
        b = window.get("nifty") or {}
        print(
            f"  {name}: net CAGR {_pct(n.get('cagr'))} DD {_pct(n.get('max_drawdown'))}  "
            f"NIFTYBEES CAGR {_pct(b.get('cagr'))} DD {_pct(b.get('max_drawdown'))}"
        )

    payload = {
        "rule": {
            "indicator": "supertrend",
            "period": PERIOD,
            "multiplier": MULTIPLIER,
            "min_close": MIN_CLOSE,
            "fill": "next month open",
            "buy_bps": BUY_BPS,
            "sell_bps": SELL_BPS,
            "book": "equal weight of every long name",
        },
        "meta": {k: v for k, v in meta.items() if k != "non_stocks"},
        "non_stocks": meta["non_stocks"],
        "summary": summary,
        "live_count": int(len(live)),
        "live_symbols": live["Symbol"].tolist() if not live.empty else [],
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=2, default=str))
    print(f"\nWrote {OUT}")


if __name__ == "__main__":
    main()
