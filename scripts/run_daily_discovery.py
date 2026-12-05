#!/usr/bin/env python3
"""Daily-bar discovery: 30 hypotheses, train/val/test 2011–2026."""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

_REPO = Path(__file__).resolve().parents[1]
_SRC = _REPO / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from quant.research.daily_discovery.backtest import backtest_signals
from quant.research.daily_discovery.data import PANEL_DEFAULT, load_panel_daily
from quant.research.daily_discovery.features import enrich_panel
from quant.research.daily_discovery.hypotheses import DAILY_HYPOTHESES
from quant.research.daily_discovery.validation import SPLITS, mask_dates, trade_metrics

REPORT = _REPO / "research" / "reports" / "daily_discovery_research_log.md"


def build_regime(df: pd.DataFrame) -> dict[str, pd.Series]:
    nb = df.loc[df["symbol"] == "NIFTYBEES"].sort_values("date")
    if nb.empty:
        return {}
    nb = enrich_panel(nb)
    bull = (nb["close"] > nb["sma200"]).reset_index(drop=True)
    return {"bull": pd.Series(bull.to_numpy(), index=nb.index)}


def regime_for_symbol(df: pd.DataFrame, regime_by_date: pd.DataFrame) -> dict[str, pd.Series] | None:
    if regime_by_date.empty:
        return None
    merged = df[["date"]].merge(regime_by_date, on="date", how="left")
    bull = merged["bull"].fillna(False)
    return {"bull": bull}


def run_hyp(
    panel: pd.DataFrame,
    spec,
    split,
    regime_dates: pd.DataFrame,
    *,
    slip_bps: float,
) -> list[float]:
    nets: list[float] = []
    for sym, g in panel.groupby("symbol", sort=False):
        if sym == "NIFTYBEES":
            continue
        g = g.sort_values("date").reset_index(drop=True)
        m = mask_dates(g["date"], split)
        g = g.loc[m].reset_index(drop=True)
        if len(g) < 80:
            continue
        reg = regime_for_symbol(g, regime_dates)
        try:
            sig = spec.signal_fn(g, reg)
        except Exception:
            continue
        if len(sig) == 0:
            continue
        trades = backtest_signals(
            g,
            sig,
            spec.side,
            hypothesis_id=spec.id,
            symbol=sym,
            hold_days=spec.hold_days,
            stop_pct=spec.stop_pct,
            target_pct=spec.target_pct,
            slip_bps=slip_bps,
        )
        nets.extend(t.net for t in trades)
    return nets


def feature_ic(panel: pd.DataFrame) -> pd.DataFrame:
    m = mask_dates(panel["date"], SPLITS[0])
    sub = panel.loc[m].dropna(subset=["fwd_ret_5d"])
    feats = ["gap", "ret_1d", "vol_ratio", "range_pct", "body_pct", "lower_wick", "upper_wick"]
    rows = []
    for f in feats:
        ok = sub[f].notna() & sub["fwd_ret_5d"].notna()
        if ok.sum() < 1000:
            continue
        ic, pv = stats.spearmanr(sub[f][ok], sub["fwd_ret_5d"][ok])
        rows.append({"feature": f, "ic_5d": ic, "p": pv, "n": int(ok.sum())})
    return pd.DataFrame(rows)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--mcp", default="https://mcp.marketsenseanalytics.com")
    p.add_argument("--slip-bps", type=float, default=5.0)
    args = p.parse_args()

    raw = load_panel_daily(PANEL_DEFAULT, mcp=args.mcp)
    panel = enrich_panel(raw)
    print(f"Panel rows {len(panel)} symbols {panel['symbol'].nunique()}")

    nb = panel.loc[panel["symbol"] == "NIFTYBEES"].sort_values("date")
    regime_dates = pd.DataFrame()
    if not nb.empty:
        nb = enrich_panel(nb)
        regime_dates = pd.DataFrame(
            {"date": nb["date"], "bull": (nb["close"] > nb["sma200"]).to_numpy()}
        )

    ic = feature_ic(panel)
    print("Feature IC (train):\n", ic.sort_values("ic_5d", key=abs, ascending=False).to_string(index=False))

    rows = []
    for spec in DAILY_HYPOTHESES:
        nt = run_hyp(panel, spec, SPLITS[0], regime_dates, slip_bps=args.slip_bps)
        nv = run_hyp(panel, spec, SPLITS[1], regime_dates, slip_bps=args.slip_bps)
        ne = run_hyp(panel, spec, SPLITS[2], regime_dates, slip_bps=args.slip_bps)
        mt, mv, me = (
            trade_metrics(np.array(nt)),
            trade_metrics(np.array(nv)),
            trade_metrics(np.array(ne)),
        )
        rows.append(
            {
                "id": spec.id,
                "name": spec.name,
                "train_pf": mt["profit_factor"],
                "val_pf": mv["profit_factor"],
                "test_pf": me["profit_factor"],
                "test_n": me["n"],
                "test_exp": me["expectancy"],
                "test_total": me["total"],
            }
        )
        print(
            f"{spec.id} TEST n={int(me['n'])} PF={me['profit_factor']:.2f} "
            f"exp={me['expectancy']*100:.2f}% total={me['total']*100:.1f}%"
        )

    passed_strict = [
        r
        for r in rows
        if r["test_pf"] > 1.3 and r["test_n"] >= 30 and r["test_exp"] > 0
        and r["train_pf"] > 1.0 and r["val_pf"] > 1.0
    ]
    passed_marginal = [
        r
        for r in rows
        if r["test_pf"] > 1.1 and r["test_n"] >= 30 and r["test_exp"] > 0
        and r["train_pf"] > 1.05 and r["val_pf"] > 1.05
    ]

    REPORT.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Daily bar discovery (2011–2026)",
        "",
        f"Splits: train ≤2018 | val 2019-21 | **test ≥2022**",
        f"CNC costs ~{args.slip_bps}bps/leg + STT delivery",
        "",
        "## Feature IC (train, 5d forward)",
        "",
        ic.to_string(index=False) if len(ic) else "_none_",
        "",
        "## Hypothesis results",
        "",
        "| ID | Name | Train PF | Val PF | Test PF | Test n | Test exp |",
        "|----|------|----------|--------|---------|--------|----------|",
    ]
    for r in rows:
        lines.append(
            f"| {r['id']} | {r['name']} | {r['train_pf']:.2f} | {r['val_pf']:.2f} | "
            f"{r['test_pf']:.2f} | {int(r['test_n'])} | {r['test_exp']*100:.3f}% |"
        )
    lines.append("")
    lines.append(f"**Strict pass (test PF>1.3):** {len(passed_strict)} / {len(rows)}")
    lines.append(f"**Marginal pass (test PF>1.1, train/val>1.05):** {len(passed_marginal)}")
    if passed_strict:
        lines.append(f"Strict: {', '.join(r['id'] for r in passed_strict)}")
    if passed_marginal:
        lines.append(f"Marginal: {', '.join(r['id'] for r in passed_marginal)}")
    REPORT.write_text("\n".join(lines) + "\n")

    print(f"\nStrict: {len(passed_strict)}/{len(DAILY_HYPOTHESES)}  Marginal: {len(passed_marginal)}")
    for r in sorted(passed_marginal, key=lambda x: -x["test_exp"]):
        print(f"  {r['id']} {r['name']} test_pf={r['test_pf']:.2f}")


if __name__ == "__main__":
    main()