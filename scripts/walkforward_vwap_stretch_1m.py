#!/usr/bin/env python3
"""Walk-forward and Monte Carlo for the session VWAP-stretch system.

Downloads the NSE 1-minute panel once into the local Upstox minute cache, then
selects fade vs continuation (and two risk settings) on the prior three months
only. The printed numbers are the untouched test months plus bootstrap and
random-side checks.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

_REPO = Path(__file__).resolve().parents[1]
_SRC = _REPO / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))
# This checkout keeps the Upstox cache under the repo data dir. The library
# default points at a Linux path that is not present here.
if not os.environ.get("QUANT_DATA_DIR") and (_REPO / "data" / "raw").is_dir():
    os.environ["QUANT_DATA_DIR"] = str(_REPO / "data")

from quant.config import UPSTOX_CACHE_DIR  # noqa: E402
from quant.data.upstox import symbol_history_path  # noqa: E402
from quant.research.intraday_1m.data import PANEL_DEFAULT  # noqa: E402
from quant.research.intraday_1m.vwap_stretch import (  # noqa: E402
    monte_carlo_days,
    path_stats,
    random_side_null,
    round_trip_cost_frac,
    sessions_from_frame,
    trade_stats,
    walk_forward,
)

MCP_DEFAULT = "https://mcp.marketsenseanalytics.com"


def _fetch_minute(mcp: str, symbol: str, limit: int) -> pd.DataFrame:
    url = f"{mcp.rstrip('/')}/api/minute/{symbol}?limit={limit}"
    req = urllib.request.Request(url, headers={"User-Agent": "quant-vwap-stretch/1.0"})
    with urllib.request.urlopen(req, timeout=300) as resp:
        bars = json.load(resp).get("bars") or []
    if not bars:
        return pd.DataFrame()
    frame = pd.DataFrame(bars)
    frame["datetime"] = pd.to_datetime(frame["datetime"], utc=True).dt.tz_convert("Asia/Kolkata")
    frame["symbol"] = symbol
    return frame.sort_values("datetime")


def _nets(trades, cost: float) -> np.ndarray:
    if not trades:
        return np.array([], dtype=np.float64)
    return np.array([t.gross - cost for t in trades], dtype=np.float64)


def _load_symbol(symbol: str, mcp: str, limit: int, refresh: bool) -> pd.DataFrame:
    path = symbol_history_path(UPSTOX_CACHE_DIR, symbol, interval="1minute")
    if path.is_file() and not refresh:
        frame = pd.read_parquet(path)
        if not frame.empty:
            frame["symbol"] = symbol
            if limit > 0:
                frame = frame.tail(limit)
            return frame
    frame = _fetch_minute(mcp, symbol, limit)
    if frame.empty:
        return frame
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_parquet(path, index=False)
    return frame


def _by_symbol(trades, cost: float) -> list[dict]:
    symbols = sorted({t.symbol for t in trades})
    rows = []
    for symbol in symbols:
        sample = [t for t in trades if t.symbol == symbol]
        stats = trade_stats(_nets(sample, cost))
        rows.append({"symbol": symbol, **stats})
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mcp", default=MCP_DEFAULT)
    parser.add_argument("--symbols", nargs="*", default=list(PANEL_DEFAULT))
    parser.add_argument("--limit", type=int, default=120_000)
    parser.add_argument("--slip-bps", type=float, default=3.0)
    parser.add_argument("--notional", type=float, default=400_000.0)
    parser.add_argument("--paths", type=int, default=10_000)
    parser.add_argument("--null-paths", type=int, default=500)
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument(
        "--out",
        type=Path,
        default=_REPO / "research" / "reports" / "vwap_stretch_1m_wf.json",
    )
    args = parser.parse_args()

    frames = []
    for symbol in args.symbols:
        frame = _load_symbol(symbol, args.mcp, args.limit, args.refresh)
        if frame.empty:
            print(f"skip {symbol}: no bars", file=sys.stderr)
            continue
        frames.append(frame)
        print(f"loaded {symbol} {len(frame)} bars", file=sys.stderr)
    if not frames:
        raise SystemExit("no minute data")

    panel = pd.concat(frames, ignore_index=True)
    sessions = sessions_from_frame(panel)
    cost = round_trip_cost_frac(args.notional, slip_bps=args.slip_bps)
    result = walk_forward(sessions, cost)
    oos_stats = trade_stats(_nets(result.oos_trades, cost))
    book = path_stats(result.daily)
    frozen_stats = trade_stats(_nets(result.frozen_trades, cost))
    frozen_book = path_stats(result.frozen_daily)
    forced_stats = trade_stats(_nets(result.forced_trades, cost))
    forced_book = path_stats(result.forced_daily)
    # The live rule stands aside, so bootstrap the forced (least-bad) path.
    # That is the distribution of results if the stand-aside rule is ignored.
    mc = monte_carlo_days(result.forced_daily, n_paths=args.paths)
    null = random_side_null(sessions, result.forced_trades, cost, n_paths=args.null_paths)

    payload = {
        "cost_bps": cost * 10_000,
        "notional": args.notional,
        "slip_bps_per_leg": args.slip_bps,
        "symbols": sorted({s.symbol for s in sessions}),
        "sessions": len(sessions),
        "first": min(s.session_date for s in sessions).isoformat(),
        "last": max(s.session_date for s in sessions).isoformat(),
        "oos": oos_stats,
        "book": book,
        "frozen_params": None
        if result.frozen_params is None
        else {
            "direction": result.frozen_params.direction,
            "dev": result.frozen_params.dev,
            "stop": result.frozen_params.stop,
        },
        "frozen_oos": frozen_stats,
        "frozen_book": frozen_book,
        "forced_oos": forced_stats,
        "forced_book": forced_book,
        "forced_by_symbol": _by_symbol(result.forced_trades, cost),
        "grid": [
            {
                "direction": cell.params.direction,
                "dev": cell.params.dev,
                "stop": cell.params.stop,
                "n": cell.n,
                "gross_bps": cell.gross_bps,
                "mean_bps": cell.mean_bps,
                "total_bps": cell.total_bps,
                "win_rate": cell.win_rate,
                "profit_factor": cell.profit_factor,
            }
            for cell in result.grid
        ],
        "monte_carlo_forced": mc,
        "random_side_forced": null,
        "by_symbol": _by_symbol(result.oos_trades, cost),
        "folds": [
            {
                "test_month": fold.test_month,
                "train": fold.train_months,
                "direction": None if fold.params is None else fold.params.direction,
                "dev": None if fold.params is None else fold.params.dev,
                "stop": None if fold.params is None else fold.params.stop,
                "n": fold.n,
                "total_bps": fold.total_bps,
                "mean_bps": fold.mean_bps,
                "win_rate": fold.win_rate,
                "profit_factor": fold.profit_factor,
                "train_median_config_bps": fold.median_config_mean_bps,
                "forced_direction": None if fold.forced is None else fold.forced.direction,
                "forced_dev": None if fold.forced is None else fold.forced.dev,
                "forced_stop": None if fold.forced is None else fold.forced.stop,
                "forced_n": fold.forced_n,
                "forced_mean_bps": fold.forced_mean_bps,
            }
            for fold in result.folds
        ],
        "daily": [
            {"date": label, "book_bps": float(value * 10_000)}
            for label, value in zip(result.daily_labels, result.daily, strict=True)
        ],
        "forced_daily": [
            {"date": label, "book_bps": float(value * 10_000)}
            for label, value in zip(result.daily_labels, result.forced_daily, strict=True)
        ],
        "reasons": {
            reason: int(sum(t.reason == reason for t in result.oos_trades))
            for reason in ("target", "stop", "time", "eod")
        },
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    print(f"cost {payload['cost_bps']:.2f} bps/round trip on notional")
    print(
        f"OOS trades {oos_stats['n']}  mean {oos_stats['mean_bps']:.2f} bps  "
        f"total {oos_stats['total_bps']:.1f} bps  PF {oos_stats['profit_factor']:.2f}  "
        f"win {oos_stats['win_rate']:.1%}"
    )
    print(
        f"book {book['total_bps']:.1f} bps on notional  sharpe {book['sharpe']:.2f}  "
        f"maxDD {book['max_dd_bps']:.1f} bps"
    )
    print(
        f"forced least-bad trades {forced_stats['n']}  mean {forced_stats['mean_bps']:.2f} bps  "
        f"book {forced_book['total_bps']:.1f} bps  sharpe {forced_book['sharpe']:.2f}"
    )
    print(
        f"MC on forced path  block P(profit) {mc['block_p_profit']:.1%}  "
        f"p05 {mc['block_p05_bps']:.1f} bps  "
        f"random-side p {null['p_value']:.3f}"
    )
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
