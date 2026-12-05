#!/usr/bin/env python3
"""Walk-forward select coarse params on H1 2026, report OOS H2 — anti-overfit RELIANCE 1m."""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

_REPO = Path(__file__).resolve().parents[1]
_SRC = _REPO / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from quant.research.explosive_research import transaction_cost  # noqa: E402
from quant.research.reliance_intraday_robust import (  # noqa: E402
    StrategyId,
    backtest_strategy,
)

MCP_DEFAULT = "https://mcp.marketsenseanalytics.com"

TRAIN_END = date(2026, 6, 30)
TEST_START = date(2026, 7, 1)

# Pre-registered (no grid) — documented in strategies/reliance_weak_morning_break_1m_trade_rules.md
FIXED_WEAK_MORNING = {
    "morning_thresh": -0.002,
    "stop_pct": 0.005,
    "side_mode": "short_only",
}

CANDIDATES: list[tuple[StrategyId, dict]] = [
    ("orb_neutral", {"stop_buffer_pct": 0.0}),
    ("orb_gap_aligned", {}),
    ("failed_or_break", {}),
]

WEAK_MORNING_GRID = [
    {"morning_thresh": t, "stop_pct": s, "side_mode": "short_only"}
    for t in (-0.0015, -0.002, -0.0025, -0.003)
    for s in (0.004, 0.005, 0.006)
]


def load_bars(mcp: str, symbol: str) -> pd.DataFrame:
    url = f"{mcp.rstrip('/')}/api/minute/{symbol}?limit=100000"
    req = urllib.request.Request(url, headers={"User-Agent": "quant-research/1.0"})
    with urllib.request.urlopen(req, timeout=300) as resp:
        bars = json.load(resp).get("bars") or []
    df = pd.DataFrame(bars)
    df["datetime"] = pd.to_datetime(df["datetime"], utc=True).dt.tz_convert("Asia/Kolkata")
    df = df.sort_values("datetime").reset_index(drop=True)
    df["session_date"] = pd.to_datetime(df["datetime"]).dt.date
    return df


def cost_on_margin(leverage: float, slip_bps: float = 3.0) -> float:
    margin = 100_000.0
    n = margin * leverage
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
    c = transaction_cost(n, "BUY", cfg_buy) + transaction_cost(n, "SELL", cfg_sell) + 40 + n * slip_bps / 10_000 * 2
    return c / margin


def net_series(trades, leverage: float, cost_m: float) -> np.ndarray:
    if not trades:
        return np.array([])
    gross = np.array([t.gross for t in trades], dtype=float)
    return (gross * leverage - cost_m) * 100


def summary(name: str, trades, leverage: float, cost_m: float) -> dict:
    nets = net_series(trades, leverage, cost_m)
    if len(nets) == 0:
        return {"name": name, "n": 0, "total": 0.0, "avg": 0.0, "wr": 0.0, "sharpe": 0.0}
    return {
        "name": name,
        "n": int(len(nets)),
        "total": float(nets.sum()),
        "avg": float(nets.mean()),
        "wr": float((nets > 0).mean()),
        "sharpe": float(nets.mean() / (nets.std() + 1e-9) * np.sqrt(len(nets))),
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--symbol", default="RELIANCE")
    p.add_argument("--mcp", default=MCP_DEFAULT)
    p.add_argument("--leverage", type=float, default=4.0)
    p.add_argument("--slip-bps", type=float, default=3.0)
    args = p.parse_args()

    df = load_bars(args.mcp, args.symbol)
    df = df[df["session_date"] >= date(2026, 1, 1)].copy()
    cost_m = cost_on_margin(args.leverage, args.slip_bps)

    print(f"Walk-forward {args.symbol} 2026 | train …{TRAIN_END} test {TEST_START}…")
    print(f"Leverage {args.leverage}x slip {args.slip_bps}bps/leg cost≈{cost_m*100:.3f}%/trade on margin\n")

    rows = []
    for sid, kw in CANDIDATES:
        tr = backtest_strategy(df, sid, date_end=TRAIN_END, **kw)
        te = backtest_strategy(df, sid, date_start=TEST_START, **kw)
        rows.append((sid, kw, summary(sid, tr, args.leverage, cost_m), summary(sid, te, args.leverage, cost_m)))

    best_train = None
    for kw in WEAK_MORNING_GRID:
        tr = backtest_strategy(df, "weak_morning_break", date_end=TRAIN_END, **kw)
        sm = summary(f"weak_morning_break{kw}", tr, args.leverage, cost_m)
        if sm["n"] < 12:
            continue
        if best_train is None or sm["total"] > best_train[0]:
            best_train = (sm["total"], kw, sm)

    if best_train:
        _, best_kw, tr_sm = best_train
        te = backtest_strategy(df, "weak_morning_break", date_start=TEST_START, **best_kw)
        te_sm = summary("weak_morning_break", te, args.leverage, cost_m)
        rows.append(("weak_morning_break", best_kw, tr_sm, te_sm))

    print("=== Fixed templates (no param search on test) ===")
    for sid, kw, tr, te in rows:
        print(f"\n{sid} {kw}")
        print(f"  TRAIN n={tr['n']} total%={tr['total']:.2f} wr={tr['wr']:.1%} sharpe={tr['sharpe']:.2f}")
        print(f"  TEST  n={te['n']} total%={te['total']:.2f} wr={te['wr']:.1%} sharpe={te['sharpe']:.2f}")
        oos_ok = te["total"] > 0 and te["n"] >= 8
        print(f"  OOS profitable: {oos_ok}")

    # Pick winner: positive OOS first, then positive train, max OOS total
    viable = [
        (sid, kw, tr, te)
        for sid, kw, tr, te in rows
        if te["n"] >= 8 and te["total"] > 0 and tr["total"] > 0
    ]
    if viable:
        pick = max(viable, key=lambda x: x[3]["total"])
        print("\n=== Grid-selected (use only for comparison, prefer FIXED below) ===")
        print(f"Strategy: {pick[0]} params={pick[1]}")
        print(f"OOS total margin% (sum trades): {pick[3]['total']:.2f}")
    else:
        print("\n=== No template passed strict OOS gate (train>0, test>0, n>=8) ===")
        fallback = max(rows, key=lambda x: x[3]["total"])
        print(f"Least-bad OOS: {fallback[0]} {fallback[1]} test total={fallback[3]['total']:.2f}%")

    print("\n=== Pre-registered FIXED weak_morning_break (anti-overfit default) ===")
    tr = backtest_strategy(df, "weak_morning_break", date_end=TRAIN_END, **FIXED_WEAK_MORNING)
    te = backtest_strategy(df, "weak_morning_break", date_start=TEST_START, **FIXED_WEAK_MORNING)
    print("TRAIN", summary("fixed", tr, args.leverage, cost_m))
    print("TEST ", summary("fixed", te, args.leverage, cost_m))


if __name__ == "__main__":
    main()