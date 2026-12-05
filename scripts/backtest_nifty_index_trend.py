#!/usr/bin/env python3
"""Backtest three Nifty timing rules that were fixed before the run.

The regime filter (close >= 12-month average and 12-month return >= 0),
Faber's 10-month average, and a 200-day average. A rule is a candidate only
when every pre-set window is profitable after costs and the 2022–2026
drawdown is shallower than buy-and-hold. If more than one qualifies, the
regime filter keeps priority. Nothing is chosen by maximizing the test window.

    PYTHONPATH=src python scripts/backtest_nifty_index_trend.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

_REPO = Path(__file__).resolve().parents[1]
_SRC = _REPO / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

import numpy as np
import pandas as pd

from quant.data.on_demand import index_history_path
from quant.config import UPSTOX_CACHE_DIR
from quant.research.daily_discovery.backtest import simulate_swing
from quant.research.daily_discovery.features import enrich_daily
from quant.research.daily_discovery.hypotheses import h24_sma200_bounce_long
from quant.research.nifty_index_trend import (
    BASE_COST,
    STRESS_COST,
    daily_timing_legs,
    equity_curve,
    faber_signal,
    monthly_table,
    monthly_timing_legs,
    regime_signal,
    slice_legs,
    sma_signal,
    summarize,
    year_returns,
)

LOT = 65  # current Nifty lot, applied to historical points only as a scale
SPLITS = {
    "train": (None, "2018-12-31"),
    "val": ("2019-01-01", "2021-12-31"),
    "test": ("2022-01-01", None),
    "test_h1": ("2022-01-01", "2023-12-31"),
    "test_h2": ("2024-01-01", None),
    "full": (None, None),
}
FUTURES_RT_BPS = BASE_COST.entry_bps + BASE_COST.exit_bps


def _plain(value):
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_plain(v) for v in value]
    if isinstance(value, float) and not np.isfinite(value):
        return None
    if isinstance(value, (np.floating,)):
        number = float(value)
        return None if not np.isfinite(number) else number
    if isinstance(value, (np.integer,)):
        return int(value)
    return value


def _pct(value) -> str:
    if value is None or (isinstance(value, float) and not np.isfinite(value)):
        return "   n/a"
    return f"{100 * value:7.2f}%"


def load_nifty() -> pd.DataFrame:
    path = index_history_path(UPSTOX_CACHE_DIR, "NIFTY", interval="day")
    if not path.is_file():
        raise SystemExit(f"Missing {path}. Sync Nifty daily bars first.")
    frame = pd.read_parquet(path)
    frame["date"] = pd.to_datetime(frame["date"])
    return frame.sort_values("date").reset_index(drop=True)


def split_report(legs: pd.DataFrame, *, periods_per_year: float) -> dict:
    out = {}
    for name, (start, end) in SPLITS.items():
        window = slice_legs(legs, start=start, end=end)
        out[name] = summarize(window, periods_per_year=periods_per_year)
    return out


def _gate(report: dict, stress_test_cagr: float | None) -> dict:
    """Profitable in every pre-set window, and a shallower test drawdown than buy-and-hold."""
    reasons = []
    for name in ("train", "val", "test", "test_h1", "test_h2"):
        cagr = report[name]["strategy"]["cagr"]
        if cagr is None or cagr <= 0:
            reasons.append(f"{name} CAGR is not positive")
    test = report["test"]
    strat_dd = test["strategy"]["max_drawdown"]
    bh_dd = test["buy_hold"]["max_drawdown"]
    if strat_dd is None or bh_dd is None or strat_dd <= bh_dd:
        reasons.append("test drawdown is not shallower than buy-and-hold")
    if stress_test_cagr is None or stress_test_cagr <= 0:
        reasons.append("test CAGR is not positive at double futures costs")
    return {"pass": not reasons, "reasons": reasons}


def bounce_transfer(daily: pd.DataFrame) -> dict:
    """D24, the only daily stock rule that cleared every split, applied to Nifty.

    Same stop, target and hold as the stock study. Cost is one futures round
    turn instead of delivery STT. This is a transfer check, not a new search.
    """
    enriched = enrich_daily(daily)
    signals = h24_sma200_bounce_long(enriched, None)
    trades = []
    cooldown = -1
    hold = 10
    for i in signals:
        i = int(i)
        if i <= cooldown or i >= len(enriched) - hold - 2:
            continue
        gross = simulate_swing(
            enriched, i, "long", hold_days=hold, stop_pct=0.05, target_pct=0.08
        )
        net = gross - FUTURES_RT_BPS / 10_000.0
        trades.append((pd.Timestamp(enriched.iloc[i]["date"]), net))
        cooldown = i + hold
    frame = pd.DataFrame(trades, columns=["date", "net"])

    def pack(start, end):
        mask = pd.Series(True, index=frame.index)
        if start:
            mask &= frame["date"] >= pd.Timestamp(start)
        if end:
            mask &= frame["date"] <= pd.Timestamp(end)
        part = frame.loc[mask, "net"]
        if part.empty:
            return {"n": 0, "profit_factor": None, "expectancy": None}
        gains = float(part[part > 0].sum())
        losses = float(-part[part < 0].sum())
        return {
            "n": int(len(part)),
            "profit_factor": None if losses == 0 else gains / losses,
            "expectancy": float(part.mean()),
        }

    return {name: pack(start, end) for name, (start, end) in SPLITS.items()}


def _print_rule(name: str, report: dict, gate: dict | None = None) -> None:
    print(f"\n{name}")
    print(f"{'split':<10} {'CAGR':>8} {'maxDD':>8} {'Sharpe':>7} {'BH CAGR':>8} {'BH DD':>8} {'in mkt':>7} {'entries':>7}")
    for split, row in report.items():
        strat = row["strategy"]
        bh = row["buy_hold"]
        sharpe = strat["sharpe"]
        sharpe_s = "   n/a" if sharpe is None else f"{sharpe:7.2f}"
        entries = strat.get("entries", 0)
        time_in = strat.get("time_in_market")
        time_s = "   n/a" if time_in is None else f"{100 * time_in:6.1f}%"
        print(
            f"{split:<10} {_pct(strat['cagr'])} {_pct(strat['max_drawdown'])} {sharpe_s} "
            f"{_pct(bh['cagr'])} {_pct(bh['max_drawdown'])} {time_s} {entries:7d}"
        )
    if gate is not None:
        verdict = "PASS" if gate["pass"] else "FAIL"
        detail = "; ".join(gate["reasons"])
        print("gate:", verdict if not detail else f"{verdict} {detail}")


def main() -> None:
    daily = load_nifty()
    monthly = monthly_table(daily)
    books = {
        "regime_sma12": monthly_timing_legs(daily, regime_signal(monthly["close"]), BASE_COST),
        "faber_sma10": monthly_timing_legs(daily, faber_signal(monthly["close"]), BASE_COST),
        "daily_sma200": daily_timing_legs(daily, sma_signal(daily["close"], window=200), BASE_COST),
    }
    stressed = {
        "regime_sma12": monthly_timing_legs(daily, regime_signal(monthly["close"]), STRESS_COST),
        "faber_sma10": monthly_timing_legs(daily, faber_signal(monthly["close"]), STRESS_COST),
        "daily_sma200": daily_timing_legs(daily, sma_signal(daily["close"], window=200), STRESS_COST),
    }
    periods = {"regime_sma12": 12.0, "faber_sma10": 12.0, "daily_sma200": 252.0}
    reports = {
        name: split_report(legs, periods_per_year=periods[name]) for name, legs in books.items()
    }
    stress_reports = {
        name: split_report(legs, periods_per_year=periods[name]) for name, legs in stressed.items()
    }
    gates = {
        name: _gate(reports[name], stress_reports[name]["test"]["strategy"]["cagr"])
        for name in books
    }
    # Preference if more than one clears the same gates: the filter this repo
    # already uses, then the published 10-month rule, then the daily average.
    candidate = next((name for name in ("regime_sma12", "faber_sma10", "daily_sma200") if gates[name]["pass"]), None)

    print(
        f"Nifty {daily['date'].min().date()} .. {daily['date'].max().date()}  "
        f"{len(daily)} sessions  {len(monthly)} months"
    )
    print(
        "Costs, bps of notional: "
        f"entry {BASE_COST.entry_bps:.1f}, exit {BASE_COST.exit_bps:.1f}, "
        f"monthly roll {BASE_COST.roll_bps:.1f}. Cash yield 0. Price index, no dividends."
    )
    for name, report in reports.items():
        _print_rule(name, report, gates[name])
    if candidate:
        print(f"\nCandidate: {candidate}")
        print(f"\n{candidate} at double entry/exit/roll costs")
        _print_rule(f"{candidate}_stress", stress_reports[candidate])
        chosen = books[candidate]
        test = slice_legs(chosen, start="2022-01-01")
        print(
            f"\nTest-window points, one current lot of {LOT}: "
            f"{test['points'].sum() * LOT:,.0f} INR, "
            f"buy-hold {test['bh_points'].sum() * LOT:,.0f} INR"
        )
        print(f"\n{candidate} year (strategy / buy-hold / time in market)")
        for row in year_returns(chosen):
            print(
                f"  {row['year']}  {_pct(row['strategy']).strip():>8}  "
                f"{_pct(row['buy_hold']).strip():>8}  {100 * row['time_in_market']:5.0f}%"
            )
    else:
        print("\nCandidate: none")
        chosen = None
        test = None

    bounce = bounce_transfer(daily)
    print("\nD24 SMA200 bounce transferred to Nifty (futures round turn, not a new search)")
    for name, row in bounce.items():
        pf = row["profit_factor"]
        pf_s = "n/a" if pf is None else f"{pf:.2f}"
        exp = row["expectancy"]
        exp_s = "n/a" if exp is None else f"{100 * exp:.3f}%"
        print(f"  {name:<10} n={row['n']:4d}  PF={pf_s:>6}  expectancy={exp_s}")

    payload = {
        "series": "NIFTY",
        "start": daily["date"].min().date().isoformat(),
        "end": daily["date"].max().date().isoformat(),
        "sessions": int(len(daily)),
        "costs_bps": {
            "entry": BASE_COST.entry_bps,
            "exit": BASE_COST.exit_bps,
            "roll": BASE_COST.roll_bps,
        },
        "candidate": candidate,
        "gates": gates,
        "rules": reports,
        "stress_test_cagr": {
            name: stress_reports[name]["test"]["strategy"]["cagr"] for name in stressed
        },
        "years": year_returns(chosen) if chosen is not None else [],
        "equity": equity_curve(chosen) if chosen is not None else [],
        "bounce_d24": bounce,
        "lot": LOT,
        "test_points": None
        if test is None
        else {
            "strategy": float(test["points"].sum()),
            "buy_hold": float(test["bh_points"].sum()),
        },
    }
    out = _REPO / "research" / "reports" / "nifty_index_trend.json"
    out.write_text(json.dumps(_plain(payload), indent=2), encoding="utf-8")
    print(f"\nWrote {out}")


if __name__ == "__main__":
    main()
