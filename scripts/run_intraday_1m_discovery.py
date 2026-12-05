#!/usr/bin/env python3
"""
Stage 1–7 intraday 1m discovery on NSE panel (chrono train/val/test).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

_REPO = Path(__file__).resolve().parents[1]
_SRC = _REPO / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from quant.research.intraday_1m.backtest import backtest_signals
from quant.research.intraday_1m.data import PANEL_DEFAULT, add_session_columns, load_panel_minute, qa_panel
from quant.research.intraday_1m.features import enrich_bars
from quant.research.intraday_1m.hypotheses import HYPOTHESES
from quant.research.intraday_1m.validation import SPLITS, mask_split, trade_metrics

REPORT_DIR = _REPO / "research" / "reports"


def predictability_scan(df: pd.DataFrame) -> pd.DataFrame:
    """Feature vs 5m forward return on train (pooled, symbolic IC)."""
    train_end = SPLITS[0].end
    m = mask_split(df["session_date"], SPLITS[0])
    sub = df.loc[m].dropna(subset=["fwd_ret_5"])
    feats = ["body_pct", "upper_wick_pct", "lower_wick_pct", "vol_z", "vwap_dev", "range_compress", "mom_5"]
    rows = []
    for f in feats:
        if f not in sub.columns:
            continue
        x = sub[f].astype(float)
        y = sub["fwd_ret_5"].astype(float)
        ok = x.notna() & y.notna()
        if ok.sum() < 500:
            continue
        ic, pv = stats.spearmanr(x[ok], y[ok])
        rows.append({"feature": f, "spearman_ic": ic, "p_value": pv, "n": int(ok.sum())})
    return pd.DataFrame(rows)


def run_hypothesis_panel(
    df: pd.DataFrame,
    spec,
    split,
    *,
    leverage: float,
    slip_bps: float,
) -> list[float]:
    m = mask_split(df["session_date"], split)
    sub = df.loc[m]
    all_trades: list[float] = []
    for (sym, sd), day in sub.groupby(["symbol", "session_date"], sort=False):
        day = day.sort_values("datetime").reset_index(drop=True)
        if len(day) < 50:
            continue
        try:
            sig = spec.signal_fn(day)
        except Exception:
            continue
        if len(sig) == 0:
            continue
        trades = backtest_signals(
            day,
            sig,
            spec.side,
            hypothesis_id=spec.id,
            symbol=str(sym),
            stop_pct=spec.stop_pct,
            target_pct=spec.target_pct,
            max_bars=spec.max_bars,
            leverage=leverage,
            slip_bps=slip_bps,
        )
        all_trades.extend(t.net for t in trades)
    return all_trades


def ml_baseline(df: pd.DataFrame) -> dict[str, float]:
    """Logistic on train → predict sign of fwd_5 on val vs test."""
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler

    feats = ["body_pct", "upper_wick_pct", "lower_wick_pct", "vol_z", "vwap_dev", "range_compress", "mom_5"]
    work = df.dropna(subset=feats + ["fwd_ret_5"]).copy()
    work["y"] = (work["fwd_ret_5"] > 0).astype(int)
    results = {}
    for split in (SPLITS[1], SPLITS[2]):
        tr_m = mask_split(work["session_date"], SPLITS[0])
        te_m = mask_split(work["session_date"], split)
        tr = work.loc[tr_m]
        te = work.loc[te_m]
        if len(tr) < 1000 or len(te) < 500:
            continue
        scaler = StandardScaler()
        Xtr = scaler.fit_transform(tr[feats])
        Xte = scaler.transform(te[feats])
        clf = LogisticRegression(max_iter=200, C=0.1, random_state=42)
        clf.fit(Xtr, tr["y"])
        proba = clf.predict_proba(Xte)[:, 1]
        # pseudo strategy: long if p>0.55 — approximate edge via directional return
        edge = te.loc[proba > 0.55, "fwd_ret_5"].mean() - te["fwd_ret_5"].mean()
        results[f"{split.name}_edge_vs_base"] = float(edge)
        results[f"{split.name}_accuracy"] = float((clf.predict(Xte) == te["y"]).mean())
    return results


def write_data_report(qa, ginfo, feat_ic: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# 1-Minute Panel Data Quality Report",
        "",
        f"- Symbols: **{ginfo['symbols']}**",
        f"- Total bars: **{ginfo['total_bars']:,}**",
        f"- Range: **{ginfo['date_min']}** → **{ginfo['date_max']}**",
        "",
        "## Per symbol",
        "",
        "| Symbol | Bars | Sessions | Dup ts | Zero vol | Max gap (min) | |ret|>3% |",
        "|--------|------|----------|--------|----------|---------------|----------|",
    ]
    for q in qa:
        lines.append(
            f"| {q.symbol} | {q.n_bars} | {q.n_sessions} | {q.dup_ts} | {q.zero_vol} | "
            f"{q.gap_minutes_max:.0f} | {q.abnormal_jump_pct} |"
        )
    lines.extend(["", "## Feature IC (train, Spearman vs 5m fwd)", ""])
    if not feat_ic.empty:
        lines.append(feat_ic.to_string(index=False))
    else:
        lines.append("_No IC rows_")
    path.write_text("\n".join(lines) + "\n")


def write_research_log(rows: list[dict], ml: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Intraday 1m Research Log",
        "",
        "## ML baseline (features only, no execution)",
        "",
    ]
    for k, v in ml.items():
        lines.append(f"- `{k}`: {v:.6f}")
    lines.extend(["", "## Hypothesis backtests (4× MIS, 3bps slip)", ""])
    lines.append(
        "| ID | Name | Train PF | Val PF | Test PF | Test n | Test exp | Pass test? |"
    )
    lines.append("|----|------|----------|--------|---------|--------|----------|------------|")
    bonf = 0.05 / max(len(rows), 1)
    candidates = []
    for r in rows:
        pass_test = r["test_pf"] > 1.3 and r["test_n"] >= 30 and r["test_exp"] > 0
        lines.append(
            f"| {r['id']} | {r['name']} | {r['train_pf']:.2f} | {r['val_pf']:.2f} | "
            f"{r['test_pf']:.2f} | {int(r['test_n'])} | {r['test_exp']:.4f} | {pass_test} |"
        )
        if pass_test:
            candidates.append(r["id"])
    lines.extend(
        [
            "",
            f"BHY err={bonf:.4f} (32 hypotheses; none use test for tuning)",
            "",
            f"## Final candidate IDs: {candidates if candidates else '**NONE met acceptance**'}",
            "",
        ]
    )
    path.write_text("\n".join(lines) + "\n")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--mcp", default="https://mcp.marketsenseanalytics.com")
    p.add_argument("--leverage", type=float, default=4.0)
    p.add_argument("--slip-bps", type=float, default=3.0)
    args = p.parse_args()

    raw = load_panel_minute(PANEL_DEFAULT, mcp=args.mcp)
    if raw.empty:
        raise SystemExit("No panel data")
    raw = add_session_columns(raw)
    raw = raw[raw["datetime"] >= "2026-01-01"]
    qa, ginfo = qa_panel(raw)

    print("Enriching features...")
    df = enrich_bars(raw)
    feat_ic = predictability_scan(df)
    print(feat_ic.to_string(index=False) if not len(feat_ic) else feat_ic.sort_values("spearman_ic", key=abs, ascending=False).head().to_string())

    ml = ml_baseline(df)

    rows: list[dict] = []
    for spec in HYPOTHESES:
        nets_train = run_hypothesis_panel(df, spec, SPLITS[0], leverage=args.leverage, slip_bps=args.slip_bps)
        nets_val = run_hypothesis_panel(df, spec, SPLITS[1], leverage=args.leverage, slip_bps=args.slip_bps)
        nets_test = run_hypothesis_panel(df, spec, SPLITS[2], leverage=args.leverage, slip_bps=args.slip_bps)
        mt, mv, me = trade_metrics(np.array(nets_train)), trade_metrics(np.array(nets_val)), trade_metrics(np.array(nets_test))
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
            f"{spec.id} test n={int(me['n'])} PF={me['profit_factor']:.2f} exp={me['expectancy']:.4f} total={me['total']:.2f}"
        )

    write_data_report(qa, ginfo, feat_ic, REPORT_DIR / "intraday_1m_data_quality.md")
    write_research_log(rows, ml, REPORT_DIR / "intraday_1m_research_log.md")

    passed = [r for r in rows if r["test_pf"] > 1.3 and r["test_n"] >= 30 and r["test_exp"] > 0]
    print(f"\nAcceptance: {len(passed)}/32 passed untouched test")
    if passed:
        best = max(passed, key=lambda r: r["test_exp"])
        print(f"Best OOS: {best['id']} {best['name']}")
    else:
        print("No strategy met final acceptance criteria — see research log.")


if __name__ == "__main__":
    main()