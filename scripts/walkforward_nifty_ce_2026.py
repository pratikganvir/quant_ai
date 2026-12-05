#!/usr/bin/env python3
"""Walk-forward Nifty call search.

Each month from April through November 2026, a rule is chosen using only
trades that could be entered before that month. Exits in the train window are
marked at the last bar before the month, so the month's prices are not used
to pick the rule. The chosen rule is then applied to that month only, starting
flat. The next month picks again.

A rule can be chosen only when its own train book has at least 6 trades,
profit factor at least 1.15, a positive total after deleting the best trade,
and a worst trade no larger than 45% of gross wins. It must also sit in a
plateau: at least four one-step neighbors exist, and at least half of them
clear the same bar. Among those, the highest train profit factor is used.

The stitched months are the result. They are not used to pick a different rule.
The stitched book is accepted only with at least 12 trades, profit factor at
least 1.15, a positive total after deleting the best trade, a positive total
after deleting the best month, and the same bound on the worst trade.
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import numpy as np

import search_nifty_ce_2026 as S

MONTHS = [
    ("2026-04-01", "2026-05-01"),
    ("2026-05-01", "2026-06-01"),
    ("2026-06-01", "2026-07-01"),
    ("2026-07-01", "2026-08-01"),
    ("2026-08-01", "2026-09-01"),
    ("2026-09-01", "2026-10-01"),
    ("2026-10-01", "2026-11-01"),
    ("2026-11-01", "2026-12-01"),
]
MNY = (-0.04, -0.02, 0.0, 0.02, 0.04, 0.08)
HOLD = (3, 5, 8, 12, 20)
STOP = (0.0, 0.25, 0.40, 0.60)
TGT = (0.0, 0.35, 0.60, 1.00)
SP_MNY = (0.0, 0.02, 0.04)
SP_HOLD = (5, 10, 20)
WIDTH = (0.02, 0.04, 0.08)
OUT = Path(__file__).resolve().parents[1] / "research" / "reports" / "nifty_ce_2026_walkforward.json"


def _steps(values: tuple[float, ...] | tuple[int, ...], current: float | int) -> list[float | int]:
    vals = list(values)
    try:
        i = vals.index(current)
    except ValueError:
        return []
    out = []
    if i > 0:
        out.append(vals[i - 1])
    if i + 1 < len(vals):
        out.append(vals[i + 1])
    return out


def neighbors(cfg: S.Cfg, index: dict[str, S.Cfg]) -> list[S.Cfg]:
    found: list[S.Cfg] = []
    naked = cfg.family in ("long", "short")
    axes: list[tuple[str, list[float]]] = []
    axes.append(("mny", _steps(MNY if naked else SP_MNY, cfg.mny)))
    axes.append(("hold", _steps(HOLD if naked else SP_HOLD, cfg.hold)))
    if naked:
        axes.append(("stop", _steps(STOP, cfg.stop)))
        axes.append(("target", _steps(TGT, cfg.target)))
    else:
        axes.append(("width", _steps(WIDTH, cfg.width)))
    for field, steps in axes:
        for value in steps:
            kw = {field: int(value) if field == "hold" else value}
            nxt = replace(cfg, **kw)
            hit = index.get(nxt.key())
            if hit is not None:
                found.append(hit)
    return found


def passes(stats: dict, min_n: int) -> bool:
    if stats["n"] < min_n or stats["pnl"] <= 0:
        return False
    if stats["pf"] is not None and stats["pf"] < 1.15:
        return False
    if (stats["ex_best"] or 0) <= 0:
        return False
    if stats["gross_win"] <= 0 or abs(stats["worst"] or 0) > 0.45 * stats["gross_win"]:
        return False
    return True


def rank_key(stats: dict) -> tuple[float, float]:
    pf = stats["pf"] if stats["pf"] is not None else 99.0
    return (pf, stats["pnl"])


def main() -> None:
    mkt = S.load_market(S.CHAIN)
    cfgs = S.configs()
    index = {c.key(): c for c in cfgs}
    dates = mkt["dates"]
    folds = []
    test_trades: list[dict] = []
    for start, end in MONTHS:
        hi = np.datetime64(start)
        lo_next = np.datetime64(end)
        limit = int(np.searchsorted(dates, hi, side="left"))
        print(f"train before {start}", flush=True)
        books: dict[str, dict] = {}
        for cfg in cfgs:
            books[cfg.key()] = S.simulate(mkt, cfg, entry_hi=hi, exit_limit=limit)["book"]
        eligible = {key for key, st in books.items() if passes(st, 6)}
        robust: list[S.Cfg] = []
        for key in eligible:
            cfg = index[key]
            neigh = neighbors(cfg, index)
            if len(neigh) < 4:
                continue
            good = sum(1 for n in neigh if n.key() in eligible)
            if good * 2 >= len(neigh):
                robust.append(cfg)
        chosen = None
        if robust:
            chosen = max(robust, key=lambda c: rank_key(books[c.key()]))
            tested = S.simulate(mkt, chosen, keep=True, entry_lo=hi, entry_hi=lo_next)
            for tr in tested["trades"]:
                tr["month"] = start[:7]
                tr["rule"] = chosen.key()
            test_trades.extend(tested["trades"])
            test_stats = tested["book"]
        else:
            test_stats = S._stats(np.array([]))
        folds.append(
            {
                "test_month": start[:7],
                "eligible": len(eligible),
                "robust": len(robust),
                "rule": None if chosen is None else S.describe(chosen),
                "key": None if chosen is None else chosen.key(),
                "train": None if chosen is None else books[chosen.key()],
                "test": test_stats,
            }
        )
        print(
            f"  eligible {len(eligible)} robust {len(robust)} "
            f"test_n {test_stats['n']} test_pnl {test_stats['pnl']}",
            flush=True,
        )

    pnls = np.array([t["pnl"] for t in test_trades], dtype=float)
    stitched = S._stats(pnls)
    by_month: dict[str, float] = {}
    for fold in folds:
        by_month[fold["test_month"]] = float(fold["test"]["pnl"])
    month_vals = np.array(list(by_month.values()), dtype=float)
    without_best_month = float(np.delete(month_vals, int(np.argmax(month_vals))).sum()) if month_vals.size else 0.0
    accepted = bool(
        passes(stitched, 12)
        and without_best_month > 0
    )
    payload = {
        "accepted": accepted,
        "stitched": stitched,
        "without_best_month": round(without_best_month, 2),
        "folds": folds,
        "trades": test_trades,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=2))
    print(json.dumps({"accepted": accepted, "stitched": stitched, "without_best_month": round(without_best_month, 2), "folds": [
        {"month": f["test_month"], "robust": f["robust"], "rule": f["rule"], "test": f["test"]} for f in folds
    ]}, indent=2))
    print("wrote", OUT)


if __name__ == "__main__":
    main()
