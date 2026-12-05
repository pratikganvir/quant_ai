#!/usr/bin/env python3
"""Backtest, walk-forward, and Monte Carlo for the Base-and-Thrust Runner.

Rules are frozen at Conviction Peak v1.0. Nothing is retuned on a later window.
The full-sample backtest is in-sample: those rules were chosen on this panel.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO / "src"))

from quant.research.conviction_peak_portfolio import (  # noqa: E402
    backtest_conviction_peak_portfolio,
    summarize_conviction_peak,
)
from quant.research.conviction_peak_signals import (  # noqa: E402
    CONVICTION_PEAK_VERSION,
    DEFAULT_CONVICTION_PEAK_PARAMS,
)

PANEL = _REPO / "data/cache/mcp_monthly_universe_min48.parquet"
OUT = _REPO / "results" / "reports" / "base_and_thrust_validation.json"
INITIAL = 100_000.0
WARMUP_MONTHS = 42
N_PATHS = 10_000
BLOCK = 12
SEED = 7

# Restarted books. Train begins once 42 months of warmup exist.
WINDOWS = (
    ("train", "2009-01-01", "2015-12-31"),
    ("val", "2016-01-01", "2019-12-31"),
    ("test", "2020-01-01", "2026-12-31"),
)


def load_panel() -> pd.DataFrame:
    df = pd.read_parquet(PANEL)
    df["Date"] = pd.to_datetime(df["Date"])
    return df


def _years(start: pd.Timestamp, end: pd.Timestamp) -> float:
    return max((end - start).days / 365.25, 1 / 12)


def _cagr(final: float, initial: float, years: float) -> float:
    if final <= 0 or initial <= 0 or years <= 0:
        return 0.0
    return (final / initial) ** (1 / years) - 1


def _max_dd(equity: pd.Series) -> float:
    peak = equity.cummax()
    return float((equity / peak - 1).min()) if len(equity) else 0.0


def trade_frame(trades: pd.DataFrame) -> pd.DataFrame:
    if trades.empty:
        return trades
    out = trades.copy()
    out["entry_date"] = pd.to_datetime(out["entry_date"])
    out["exit_date"] = pd.to_datetime(out["exit_date"])
    out["ret"] = out["exit_px"] / out["entry_px"] - 1.0
    return out


def trade_stats(trades: pd.DataFrame) -> dict:
    if trades.empty:
        return {
            "n_trades": 0,
            "hit_rate": 0.0,
            "n_ge_100pct": 0,
            "n_ge_200pct": 0,
            "worst_leg": 0.0,
            "median_leg": 0.0,
            "gross_profit_from_2x": 0.0,
            "top3_share_of_gross_profit": 0.0,
        }
    r = trades["ret"]
    pnl = trades["pnl"].astype(float)
    gross = float(pnl.clip(lower=0).sum())
    from_2x = float(pnl.loc[r >= 1.0].clip(lower=0).sum())
    top3 = float(pnl.clip(lower=0).nlargest(3).sum())
    return {
        "n_trades": int(len(trades)),
        "hit_rate": float((r > 0).mean()),
        "n_ge_100pct": int((r >= 1.0).sum()),
        "n_ge_200pct": int((r >= 2.0).sum()),
        "worst_leg": float(r.min()),
        "median_leg": float(r.median()),
        "gross_profit_from_2x": from_2x / gross if gross > 0 else 0.0,
        "top3_share_of_gross_profit": top3 / gross if gross > 0 else 0.0,
    }


def book_stats(trades: pd.DataFrame, equity: pd.DataFrame, initial: float) -> dict:
    summary = summarize_conviction_peak(trades, equity, {"initial_capital": initial})
    eq = equity["equity"].astype(float)
    rets = eq.pct_change().dropna()
    sharpe = 0.0
    if len(rets) > 2 and float(rets.std()) > 0:
        sharpe = float(rets.mean() / rets.std() * np.sqrt(12))
    out = {
        "start": str(pd.Timestamp(equity["Date"].iloc[0]).date()) if len(equity) else None,
        "end": str(pd.Timestamp(equity["Date"].iloc[-1]).date()) if len(equity) else None,
        "final_equity": summary.final_equity,
        "total_return": summary.total_return_pct / 100.0,
        "cagr": summary.cagr_pct / 100.0,
        "max_drawdown": summary.max_drawdown_pct / 100.0,
        "sharpe_monthly": sharpe,
        **trade_stats(trade_frame(trades)),
    }
    return out


def bench_stats(panel: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp) -> dict:
    b = (
        panel.loc[panel["Symbol"] == "NIFTYBEES", ["Date", "Close"]]
        .drop_duplicates("Date")
        .sort_values("Date")
    )
    b = b.loc[(b["Date"] >= start) & (b["Date"] <= end)]
    if len(b) < 2:
        return {"cagr": None, "max_drawdown": None}
    close = b["Close"].astype(float)
    years = _years(b["Date"].iloc[0], b["Date"].iloc[-1])
    return {
        "cagr": _cagr(float(close.iloc[-1]), float(close.iloc[0]), years),
        "max_drawdown": _max_dd(close.reset_index(drop=True)),
    }


def slice_panel(panel: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
    warm = start - pd.DateOffset(months=WARMUP_MONTHS)
    return panel.loc[(panel["Date"] >= warm) & (panel["Date"] <= end)].copy()


def rescale_window(
    trades: pd.DataFrame,
    equity: pd.DataFrame,
    start: pd.Timestamp,
    end: pd.Timestamp,
    initial: float,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    eq = equity.loc[equity["Date"] >= start].copy()
    if eq.empty:
        return trades.iloc[0:0], eq
    base = float(eq["equity"].iloc[0])
    if base <= 0:
        return trades.iloc[0:0], eq.iloc[0:0]
    eq["equity"] = eq["equity"] / base * initial
    tr = trade_frame(trades)
    if tr.empty:
        return tr, eq
    # Rupee pnl scales with the equity rebase. Percents do not.
    scale = initial / base
    tr = tr.loc[(tr["entry_date"] >= start) & (tr["entry_date"] <= end)].copy()
    tr["pnl"] = tr["pnl"] * scale
    tr["shares"] = tr["shares"] * scale
    return tr, eq


def era_from_continuous(
    trades: pd.DataFrame,
    equity: pd.DataFrame,
    start: str,
    end: str,
) -> dict:
    s, e = pd.Timestamp(start), pd.Timestamp(end)
    eq = equity.loc[(equity["Date"] >= s) & (equity["Date"] <= e)].copy()
    if len(eq) < 2:
        return {"start": start, "end": end, "cagr": None}
    a = float(eq["equity"].iloc[0])
    b = float(eq["equity"].iloc[-1])
    years = _years(eq["Date"].iloc[0], eq["Date"].iloc[-1])
    tr = trade_frame(trades)
    tr = tr.loc[(tr["entry_date"] >= s) & (tr["entry_date"] <= e)] if len(tr) else tr
    return {
        "start": str(eq["Date"].iloc[0].date()),
        "end": str(eq["Date"].iloc[-1].date()),
        "cagr": _cagr(b, a, years),
        "total_return": b / a - 1.0,
        "max_drawdown": _max_dd(eq["equity"].astype(float).reset_index(drop=True)),
        "entries": int(len(tr)),
        **{k: v for k, v in trade_stats(tr).items() if k != "n_trades"},
    }


def _pack_paths(terminal: np.ndarray, dd: np.ndarray) -> dict:
    return {
        "p_finish_up": float((terminal > 1).mean()),
        "p05_multiple": float(np.quantile(terminal, 0.05)),
        "p50_multiple": float(np.quantile(terminal, 0.50)),
        "p95_multiple": float(np.quantile(terminal, 0.95)),
        "p50_max_dd": float(np.quantile(dd, 0.50)),
        "p95_max_dd": float(np.quantile(dd, 0.05)),  # more negative
        "p_dd_past_book_fuse": float((dd <= -0.28).mean()),
        "p_dd_past_50": float((dd <= -0.50).mean()),
    }


def monte_carlo(equity: pd.DataFrame, *, n_paths: int = N_PATHS, block: int = BLOCK, seed: int = SEED) -> dict:
    rets = equity["equity"].astype(float).pct_change().dropna().to_numpy()
    n = len(rets)
    if n < 24:
        return {"n_months": int(n)}
    rng = np.random.default_rng(seed)
    iid = rng.choice(rets, size=(n_paths, n), replace=True)
    block = max(1, block)
    n_blocks = int(np.ceil(n / block))
    starts = rng.integers(0, n, size=(n_paths, n_blocks))
    blocked = np.empty((n_paths, n_blocks * block), dtype=np.float64)
    for b in range(n_blocks):
        idx = (starts[:, b : b + 1] + np.arange(block)) % n
        blocked[:, b * block : (b + 1) * block] = rets[idx]
    blocked = blocked[:, :n]

    def _term_dd(paths: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        eq = np.cumprod(1.0 + paths, axis=1)
        peak = np.maximum.accumulate(eq, axis=1)
        dd = (eq / peak - 1.0).min(axis=1)
        return eq[:, -1], dd

    iid_t, iid_dd = _term_dd(iid)
    blk_t, blk_dd = _term_dd(blocked)
    return {
        "n_months": int(n),
        "n_paths": int(n_paths),
        "block_months": int(block),
        "iid": _pack_paths(iid_t, iid_dd),
        "block": _pack_paths(blk_t, blk_dd),
    }


def main() -> None:
    panel = load_panel()
    params = {**DEFAULT_CONVICTION_PEAK_PARAMS, "initial_capital": INITIAL}
    print(f"panel {panel['Date'].min().date()} → {panel['Date'].max().date()}  symbols {panel['Symbol'].nunique()}")

    trades, equity = backtest_conviction_peak_portfolio(panel, params)
    equity["Date"] = pd.to_datetime(equity["Date"])
    full = book_stats(trades, equity, INITIAL)
    span = (pd.Timestamp(full["start"]), pd.Timestamp(full["end"]))
    full["niftybees"] = bench_stats(panel, *span)
    print(
        f"FULL  CAGR {full['cagr']:.1%}  DD {full['max_drawdown']:.1%}  "
        f"trades {full['n_trades']}  ≥2x {full['n_ge_100pct']}  hit {full['hit_rate']:.1%}"
    )

    continuous = {}
    for name, start, end in WINDOWS:
        row = era_from_continuous(trades, equity, start, end)
        s = pd.Timestamp(row["start"]) if row.get("start") else pd.Timestamp(start)
        e = pd.Timestamp(row["end"]) if row.get("end") else pd.Timestamp(end)
        row["niftybees"] = bench_stats(panel, s, e)
        continuous[name] = row
        if row.get("cagr") is not None:
            print(
                f"ERA {name:5} {row['start']}→{row['end']}  CAGR {row['cagr']:.1%}  "
                f"DD {row['max_drawdown']:.1%}  entries {row['entries']}"
            )

    restarted = {}
    for name, start, end in WINDOWS:
        s, e = pd.Timestamp(start), pd.Timestamp(end)
        sl = slice_panel(panel, s, e)
        tr, eq = backtest_conviction_peak_portfolio(sl, params)
        if eq.empty:
            restarted[name] = {"cagr": None}
            continue
        eq["Date"] = pd.to_datetime(eq["Date"])
        tr, eq = rescale_window(tr, eq, s, min(e, panel["Date"].max()), INITIAL)
        if eq.empty:
            restarted[name] = {"cagr": None}
            continue
        row = book_stats(tr, eq, INITIAL)
        row["niftybees"] = bench_stats(panel, pd.Timestamp(row["start"]), pd.Timestamp(row["end"]))
        restarted[name] = row
        print(
            f"RESTART {name:5} {row['start']}→{row['end']}  CAGR {row['cagr']:.1%}  "
            f"DD {row['max_drawdown']:.1%}  trades {row['n_trades']}  ≥2x {row['n_ge_100pct']}"
        )

    mc_full = monte_carlo(equity)
    test_eq = equity.loc[equity["Date"] >= "2020-01-01"]
    mc_test = monte_carlo(test_eq)
    print(
        "MC block full  "
        f"P(up) {mc_full['block']['p_finish_up']:.1%}  "
        f"p05 {mc_full['block']['p05_multiple']:.2f}x  "
        f"p50 {mc_full['block']['p50_multiple']:.2f}x  "
        f"P(DD≤-28%) {mc_full['block']['p_dd_past_book_fuse']:.1%}"
    )

    payload = {
        "version": CONVICTION_PEAK_VERSION,
        "initial_capital": INITIAL,
        "note": (
            "Rules frozen at Conviction Peak v1.0, which was calibrated on this same panel. "
            "Full-sample results are in-sample. Walk-forward does not retune. "
            "Restarted windows get 42 months of indicator warmup and are force-flat at the window end. "
            "Monte Carlo is a 12-month block bootstrap of realized monthly book returns, not a new market."
        ),
        "full": full,
        "continuous_eras": continuous,
        "restarted_windows": restarted,
        "monte_carlo_full": mc_full,
        "monte_carlo_test_era": mc_test,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=2))
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
