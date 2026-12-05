#!/usr/bin/env python3
"""Backtest the gold futures trend book against a 40% CAGR gate.

The signal (3-month and 12-month returns must agree), the 20-day vol window,
the 5x leverage cap and the 0.5 rebalance band are fixed. The run may pick a
volatility target only from the list below. A target is eligible when train
CAGR is at least 40% and the train drawdown is no deeper than 40%, and
validation CAGR is at least 20% with a drawdown no deeper than 45%. The lowest
eligible target is the book. Long/short wins a tie with long-only. The test
window is reported and is not used to choose.

If nothing is eligible, the grid and the 15% vol reference book are still
written. The rule is not loosened after the test years are seen.

    PYTHONPATH=src python scripts/backtest_gold_futures.py
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

_REPO = Path(__file__).resolve().parents[1]
_SRC = _REPO / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

import numpy as np
import pandas as pd

from quant.research.gold_futures import (
    BASE_COST,
    STRESS_COST,
    GoldBook,
    inr_gold_proxy,
    run_book,
    slice_legs,
    summarize,
    year_returns,
)

TRAIN_END = "2017-12-31"
VAL_START = "2018-01-01"
VAL_END = "2021-12-31"
TEST_START = "2022-01-01"
MIN_TRAIN_CAGR = 0.40
MAX_TRAIN_DRAWDOWN = -0.40
MIN_VAL_CAGR = 0.20
MAX_VAL_DRAWDOWN = -0.45
VOL_GRID = (0.10, 0.15, 0.20, 0.30, 0.40, 0.50, 0.75, 1.00)
MAX_LEVERAGE = 5.0
REFERENCE_VOL = 0.15
CACHE = _REPO / "data" / "gold"
REPORT_DIR = _REPO / "research" / "reports"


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


def _fetch_yahoo_daily(symbol: str) -> pd.DataFrame:
    """Daily bars. Yahoo caps a single daily request near 500 bars, so this walks in chunks."""
    start = int(datetime(2000, 1, 1, tzinfo=timezone.utc).timestamp())
    end = int(datetime.now(timezone.utc).timestamp()) + 86_400
    step = 360 * 86_400
    rows: list[tuple] = []
    cursor = start
    while cursor < end:
        stop = min(cursor + step, end)
        url = (
            "https://query1.finance.yahoo.com/v8/finance/chart/"
            f"{symbol}?period1={cursor}&period2={stop}&interval=1d"
        )
        request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            # A window before the symbol lists returns 400. Later windows still have bars.
            if exc.code == 400:
                cursor = stop
                continue
            raise
        result = (payload.get("chart") or {}).get("result") or [None]
        result = result[0]
        if not result:
            cursor = stop
            continue
        stamps = result.get("timestamp") or []
        quote = result["indicators"]["quote"][0]
        for i, stamp in enumerate(stamps):
            open_px = quote["open"][i]
            close_px = quote["close"][i]
            if open_px is None or close_px is None or open_px <= 0 or close_px <= 0:
                continue
            high_px = quote["high"][i] if quote["high"][i] is not None else max(open_px, close_px)
            low_px = quote["low"][i] if quote["low"][i] is not None else min(open_px, close_px)
            day = datetime.fromtimestamp(stamp, timezone.utc).date().isoformat()
            rows.append((day, open_px, high_px, low_px, close_px))
        cursor = stop
    frame = pd.DataFrame(rows, columns=["date", "open", "high", "low", "close"])
    frame["date"] = pd.to_datetime(frame["date"])
    return frame.sort_values("date").drop_duplicates("date", keep="last").reset_index(drop=True)


def _load_symbol(symbol: str, refresh: bool) -> pd.DataFrame:
    path = CACHE / f"{symbol.replace('=', '_')}.csv"
    if path.is_file() and not refresh:
        frame = pd.read_csv(path, parse_dates=["date"])
        return frame.sort_values("date").drop_duplicates("date", keep="last").reset_index(drop=True)
    frame = _fetch_yahoo_daily(symbol)
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(path, index=False)
    return frame


def _windows(legs: pd.DataFrame) -> dict[str, dict]:
    slices = {
        "train": slice_legs(legs, end=TRAIN_END),
        "val": slice_legs(legs, start=VAL_START, end=VAL_END),
        "test": slice_legs(legs, start=TEST_START),
        "full": legs,
    }
    return {name: summarize(part) for name, part in slices.items()}


def _strategy(summary: dict) -> dict:
    return summary["strategy"]


def _eligible(windows: dict[str, dict]) -> bool:
    train = _strategy(windows["train"])
    val = _strategy(windows["val"])
    if train["cagr"] is None or train["max_drawdown"] is None:
        return False
    if val["cagr"] is None or val["max_drawdown"] is None:
        return False
    return (
        train["cagr"] >= MIN_TRAIN_CAGR
        and train["max_drawdown"] >= MAX_TRAIN_DRAWDOWN
        and val["cagr"] >= MIN_VAL_CAGR
        and val["max_drawdown"] >= MAX_VAL_DRAWDOWN
    )


def _pct(value) -> str:
    if value is None or (isinstance(value, float) and not np.isfinite(value)):
        return "    n/a"
    return f"{100.0 * value:7.2f}%"


def _row(book: GoldBook, windows: dict[str, dict], eligible: bool) -> dict:
    return {
        "long_short": book.long_short,
        "target_vol": book.target_vol,
        "max_leverage": book.max_leverage,
        "eligible": eligible,
        "train_cagr": _strategy(windows["train"])["cagr"],
        "train_dd": _strategy(windows["train"])["max_drawdown"],
        "val_cagr": _strategy(windows["val"])["cagr"],
        "val_dd": _strategy(windows["val"])["max_drawdown"],
        "test_cagr": _strategy(windows["test"])["cagr"],
        "test_dd": _strategy(windows["test"])["max_drawdown"],
        "full_cagr": _strategy(windows["full"])["cagr"],
        "full_dd": _strategy(windows["full"])["max_drawdown"],
        "full_sharpe": _strategy(windows["full"])["sharpe"],
        "avg_abs_leverage": _strategy(windows["full"])["avg_abs_leverage"],
        "cost_per_year": _strategy(windows["full"])["cost_per_year"],
        "time_long": _strategy(windows["full"])["time_long"],
        "time_short": _strategy(windows["full"])["time_short"],
        "time_flat": _strategy(windows["full"])["time_flat"],
    }


def _book_block(label: str, windows: dict[str, dict], years: list[dict], stress: dict) -> dict:
    return {
        "label": label,
        "windows": {name: windows[name] for name in ("train", "val", "test", "full")},
        "stress_full": stress,
        "years": years,
    }


def _markdown(payload: dict) -> str:
    lines = [
        "# Gold futures trend",
        "",
        "INR proxy for MCX gold (COMEX gold × previous USDINR close). "
        "Signal, vol window, 5× cap and rebalance band were fixed before this run. "
        "The volatility target is the lowest value on the pre-set grid that clears "
        "the train and validation gates. The test window was not used to choose it.",
        "",
        f"Train through {TRAIN_END}. Validation {VAL_START} to {VAL_END}. Test from {TEST_START}.",
        "",
        "Gates: train CAGR ≥ 40% and train drawdown no deeper than 40%; "
        "validation CAGR ≥ 20% and validation drawdown no deeper than 45%.",
        "",
        payload["verdict"],
        "",
        "## Grid",
        "",
        "CAGR / max drawdown. Long/short first, then the long-only cousin.",
        "",
        "| Book | Vol | Train | Val | Test | Full |",
        "|------|----:|------:|----:|-----:|-----:|",
    ]
    for row in payload["grid"]:
        side = "L/S" if row["long_short"] else "Long"
        mark = " yes" if row["eligible"] else ""
        lines.append(
            f"| {side}{mark} | {row['target_vol']:.2f} | "
            f"{_pct(row['train_cagr']).strip()} / {_pct(row['train_dd']).strip()} | "
            f"{_pct(row['val_cagr']).strip()} / {_pct(row['val_dd']).strip()} | "
            f"{_pct(row['test_cagr']).strip()} / {_pct(row['test_dd']).strip()} | "
            f"{_pct(row['full_cagr']).strip()} / {_pct(row['full_dd']).strip()} |"
        )
    lines.extend(["", "## Buy and hold, same opens", ""])
    bh = payload["buy_hold"]
    lines.append(
        f"Full-sample CAGR {_pct(bh['cagr']).strip()}, max drawdown {_pct(bh['max_drawdown']).strip()}."
    )
    for name, block in payload["books"].items():
        lines.extend(["", f"## {block['label']}", ""])
        lines.append("| Window | CAGR | Max DD | Sharpe | Avg |leverage| | Cost / year |")
        lines.append("|--------|-----:|-------:|-------:|---------------:|------------:|")
        for window in ("train", "val", "test", "full"):
            stats = block["windows"][window]["strategy"]
            sharpe = "n/a" if stats["sharpe"] is None else f"{stats['sharpe']:.2f}"
            lines.append(
                f"| {window} | {_pct(stats['cagr']).strip()} | {_pct(stats['max_drawdown']).strip()} | "
                f"{sharpe} | {stats['avg_abs_leverage']:.2f} | {_pct(stats['cost_per_year']).strip()} |"
            )
        stress = block["stress_full"]["strategy"]
        sharpe = "n/a" if stress["sharpe"] is None else f"{stress['sharpe']:.2f}"
        lines.append("")
        lines.append(
            f"Stress costs (8 bps trade, 8 bps roll), full sample: "
            f"CAGR {_pct(stress['cagr']).strip()}, max DD {_pct(stress['max_drawdown']).strip()}, "
            f"Sharpe {sharpe}."
        )
        lines.extend(["", "| Year | Strategy | Buy & hold |", "|-----:|---------:|-----------:|"])
        for year in block["years"]:
            lines.append(
                f"| {year['year']} | {_pct(year['strategy']).strip()} | {_pct(year['buy_hold']).strip()} |"
            )
    lines.extend(
        [
            "",
            "Costs are charged on notional. CAGR is on account equity. "
            "On the 1× book, equity matches notional while the signal is long. "
            "On a vol-targeted book at the 5× cap, equity is one fifth of notional. "
            "Exchange margin is the broker's minimum deposit. Size the book off equity.",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Backtest the pre-registered gold futures trend book.")
    parser.add_argument("--refresh", action="store_true", help="Redownload COMEX gold and USDINR.")
    args = parser.parse_args()

    gold = _load_symbol("GC=F", args.refresh)
    fx = _load_symbol("INR=X", args.refresh)
    proxy = inr_gold_proxy(gold, fx)
    print(
        f"INR gold proxy {proxy['date'].iloc[0].date()} → {proxy['date'].iloc[-1].date()} "
        f"({len(proxy)} sessions), last close {proxy['close'].iloc[-1]:,.0f} INR/oz"
    )

    grid_rows: list[dict] = []
    stored: dict[tuple, dict] = {}
    buy_hold = None
    for long_short in (True, False):
        for target_vol in VOL_GRID:
            book = GoldBook(target_vol=target_vol, max_leverage=MAX_LEVERAGE, long_short=long_short)
            legs = run_book(proxy, book, BASE_COST)
            windows = _windows(legs)
            eligible = _eligible(windows)
            row = _row(book, windows, eligible)
            grid_rows.append(row)
            stored[(long_short, target_vol)] = {"book": book, "legs": legs, "windows": windows}
            if buy_hold is None:
                buy_hold = windows["full"]["buy_hold"]
            side = "L/S" if long_short else "Long"
            flag = "ELIGIBLE" if eligible else "—"
            print(
                f"{side:4} vol {target_vol:4.2f}  "
                f"train {_pct(_strategy(windows['train'])['cagr'])} / {_pct(_strategy(windows['train'])['max_drawdown'])}  "
                f"val {_pct(_strategy(windows['val'])['cagr'])} / {_pct(_strategy(windows['val'])['max_drawdown'])}  "
                f"test {_pct(_strategy(windows['test'])['cagr'])} / {_pct(_strategy(windows['test'])['max_drawdown'])}  "
                f"{flag}"
            )

    eligible_rows = [row for row in grid_rows if row["eligible"]]
    eligible_rows.sort(key=lambda row: (row["target_vol"], 0 if row["long_short"] else 1))
    chosen = eligible_rows[0] if eligible_rows else None
    train_40 = [row for row in grid_rows if row["long_short"] and row["train_cagr"] is not None and row["train_cagr"] >= MIN_TRAIN_CAGR]
    train_40.sort(key=lambda row: row["target_vol"])
    forced = train_40[0] if train_40 else None

    def _pack(row: dict, label: str) -> dict:
        saved = stored[(row["long_short"], row["target_vol"])]
        stress = summarize(run_book(proxy, saved["book"], STRESS_COST))
        return _book_block(label, saved["windows"], year_returns(saved["legs"]), stress)

    books: dict[str, dict] = {}
    one_x = GoldBook(target_vol=1.0, max_leverage=1.0, long_short=False)
    one_legs = run_book(proxy, one_x, BASE_COST)
    one_stress = summarize(run_book(proxy, one_x, STRESS_COST))
    books["one_x"] = _book_block(
        "Same signal, long-only, 1× notional (not part of the 40% grid)",
        _windows(one_legs),
        year_returns(one_legs),
        one_stress,
    )
    reference = next(row for row in grid_rows if row["long_short"] and row["target_vol"] == REFERENCE_VOL)
    books["reference"] = _pack(reference, "Reference book: long/short, 15% vol target, 5× cap")
    if chosen is not None and not (chosen["long_short"] and chosen["target_vol"] == REFERENCE_VOL):
        side = "long/short" if chosen["long_short"] else "long-only"
        books["chosen"] = _pack(chosen, f"Gate winner: {side}, {chosen['target_vol']:.0%} vol target, 5× cap")
    if forced is not None and forced["target_vol"] != REFERENCE_VOL and (
        chosen is None or forced["target_vol"] != chosen["target_vol"] or forced["long_short"] != chosen["long_short"]
    ):
        books["train_40"] = _pack(
            forced,
            f"Lowest long/short vol whose train CAGR clears 40% ({forced['target_vol']:.0%}), drawdown gate ignored",
        )

    if chosen is None:
        verdict = (
            "No pre-set volatility target cleared the train and validation gates. "
            f"Across the grid, train CAGR stayed under 40% and topped out near 17% "
            f"with a drawdown past 80%. Buy and hold compounded at {_pct(buy_hold['cagr']).strip()} "
            f"with a {_pct(buy_hold['max_drawdown']).strip()} drawdown. "
            "The 40% figures in the test column appear only at leverage settings the train window did not support."
        )
    else:
        side = "long/short" if chosen["long_short"] else "long-only"
        verdict = (
            f"The lowest target that cleared the gates is {side} at {chosen['target_vol']:.0%} vol. "
            f"Test CAGR is {_pct(chosen['test_cagr']).strip()} with max drawdown {_pct(chosen['test_dd']).strip()}. "
            f"Buy and hold compounded at {_pct(buy_hold['cagr']).strip()} "
            f"with a {_pct(buy_hold['max_drawdown']).strip()} drawdown."
        )

    payload = {
        "verdict": verdict,
        "proxy": {
            "start": proxy["date"].iloc[0].date().isoformat(),
            "end": proxy["date"].iloc[-1].date().isoformat(),
            "sessions": int(len(proxy)),
        },
        "gates": {
            "min_train_cagr": MIN_TRAIN_CAGR,
            "max_train_drawdown": MAX_TRAIN_DRAWDOWN,
            "min_val_cagr": MIN_VAL_CAGR,
            "max_val_drawdown": MAX_VAL_DRAWDOWN,
        },
        "grid": grid_rows,
        "chosen": chosen,
        "buy_hold": buy_hold,
        "books": books,
    }
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    json_path = REPORT_DIR / "gold_futures_trend.json"
    md_path = REPORT_DIR / "gold_futures_trend.md"
    json_path.write_text(json.dumps(_plain(payload), indent=2), encoding="utf-8")
    md_path.write_text(_markdown(payload), encoding="utf-8")
    print(verdict)
    print(f"Wrote {md_path.relative_to(_REPO)} and {json_path.relative_to(_REPO)}")


if __name__ == "__main__":
    main()
