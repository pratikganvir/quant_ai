#!/usr/bin/env python3
"""Pre-registered Nifty call backtest on the synced daily option cache.

The synced book has no expired cycles. The only chain with a session on
essentially every day from 2025-12-02 through 2026-11-30 is the 29 Dec 2026
monthly. This script trades that chain only. Rules below were fixed before
looking at P&L. They are not a parameter search.

Signal at the close of day t (synthetic forward and option volume/close).
Fill at the next session's open. One lot, one position at a time.
Same-bar stop and target: stop is filled first.

Costs follow the NSE option schedule: STT on premium, seller, 0.10% through
31 Mar 2026 and 0.15% from 1 Apr 2026 (Finance Act 2026); NSE transaction
charge 0.03553% each side; stamp 0.003% on the buy; SEBI 0.0001% each side;
GST 18% on brokerage, exchange, and SEBI; brokerage Rs 20 per order.
Slippage is 1.0 premium point per leg per side (quote cross), not tuned.

Split, fixed in calendar time:
  in-sample  entry date < 2026-07-01
  holdout    entry date >= 2026-07-01

A rule can be selected only from in-sample results. The holdout is reported
after that choice.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

# --- pre-registered constants (do not tune on results) ---
CHAIN_EXPIRY = "2026-12-29"
RATE = 0.065
SLIP_PTS = 1.0
MIN_VOL = 5_000
MIN_VOL_SHORT = 2_000
PREM_MIN = 50.0
PREM_MAX = 3_000.0
BROKERAGE_PER_ORDER = 20.0
EXCHANGE_RATE = 0.0003553
STAMP_RATE = 0.00003
SEBI_RATE = 0.000001
GST_RATE = 0.18
STT_BEFORE = 0.0010
STT_AFTER = 0.0015
STT_CHANGE = date(2026, 4, 1)
SPLIT = pd.Timestamp("2026-07-01")
SMA_FAST = 20
SMA_SLOW = 50
PULLBACK_DAYS = 5
PULLBACK_RET = -0.02
BREAKOUT_DAYS = 20
OTM_MULT = 1.01
SPREAD_SHORT_MULT = 1.025
HOLD_TREND = 10
HOLD_PULLBACK = 5
HOLD_BREAKOUT = 8
HOLD_SPREAD = 10
HOLD_CONTROL = 10
STOP_TREND = 0.25
TGT_TREND = 0.40
STOP_PULLBACK = 0.30
TGT_PULLBACK = 0.45
STOP_BREAKOUT = 0.35
TGT_BREAKOUT = 0.55

ROOT = Path(__file__).resolve().parents[1]
BARS_PATH = ROOT / "data" / "cache" / "nifty_opt_2026" / "bars.parquet"
OUT_PATH = ROOT / "research" / "reports" / "nifty_ce_2026_preregistered.json"


@dataclass
class Trade:
    rule: str
    signal_date: str
    entry_date: str
    exit_date: str
    strike: float
    short_strike: float | None
    entry_px: float
    exit_px: float
    qty: int
    pnl: float
    ret_on_debit: float
    reason: str
    dte: int
    costs: float


def stt_rate(day: date) -> float:
    return STT_BEFORE if day < STT_CHANGE else STT_AFTER


def statutory_cost(premium: float, qty: int, side: str, day: date) -> float:
    """Rupee cost of one option fill. Premium is the traded price (after slippage)."""
    turn = max(premium, 0.0) * qty
    exch = EXCHANGE_RATE * turn
    sebi = SEBI_RATE * turn
    brok = BROKERAGE_PER_ORDER
    stt = stt_rate(day) * turn if side == "SELL" else 0.0
    stamp = STAMP_RATE * turn if side == "BUY" else 0.0
    gst = GST_RATE * (exch + sebi + brok)
    return brok + exch + sebi + stt + stamp + gst


def load_chain(path: Path) -> pd.DataFrame:
    df = pd.read_parquet(path)
    df["date"] = pd.to_datetime(df["date"])
    df["expiry"] = pd.to_datetime(df["expiry"])
    df = df.loc[df["expiry"] == CHAIN_EXPIRY].copy()
    df = df.loc[~df["weekly"].astype(bool)].copy()
    for col in ("open", "high", "low", "close", "volume", "strike"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.dropna(subset=["date", "strike", "open", "high", "low", "close", "volume"])
    df = df.loc[(df["open"] > 0) & (df["high"] > 0) & (df["low"] > 0) & (df["close"] > 0)]
    df["option_type"] = df["option_type"].astype(str).str.upper()
    df["lot_size"] = pd.to_numeric(df["lot_size"], errors="coerce")
    return df.sort_values(["date", "option_type", "strike"]).reset_index(drop=True)


def synthetic_forward(chain: pd.DataFrame) -> pd.DataFrame:
    """Put-call parity forward for the chain expiry. Median of liquid near-ATM strikes."""
    ce = chain.loc[chain["option_type"] == "CE", ["date", "strike", "close", "volume"]]
    pe = chain.loc[chain["option_type"] == "PE", ["date", "strike", "close", "volume"]]
    m = ce.merge(pe, on=["date", "strike"], suffixes=("_c", "_p"))
    m = m.loc[(m["volume_c"] >= 500) & (m["volume_p"] >= 500)]
    m = m.loc[(m["close_c"] > 1) & (m["close_p"] > 1)]
    m["t_years"] = (pd.Timestamp(CHAIN_EXPIRY) - m["date"]).dt.days.clip(lower=1) / 365.0
    m["fwd"] = m["strike"] + (m["close_c"] - m["close_p"]) * np.exp(RATE * m["t_years"])
    rows: list[dict] = []
    for dt, g in m.groupby("date", sort=True):
        med = float(g["fwd"].median())
        near = g.loc[(g["fwd"] - med).abs() <= 300]
        if near.empty:
            near = g
        near = near.assign(liq=near["volume_c"] + near["volume_p"])
        top = near.nlargest(min(5, len(near)), "liq")
        rows.append(
            {
                "date": dt,
                "fwd": float(top["fwd"].median()),
                "n_pairs": int(len(g)),
            }
        )
    out = pd.DataFrame(rows).sort_values("date").reset_index(drop=True)
    out["sma_fast"] = out["fwd"].rolling(SMA_FAST, min_periods=SMA_FAST).mean()
    out["sma_slow"] = out["fwd"].rolling(SMA_SLOW, min_periods=SMA_SLOW).mean()
    out["ret_pull"] = out["fwd"] / out["fwd"].shift(PULLBACK_DAYS) - 1.0
    out["hi_break"] = out["fwd"].rolling(BREAKOUT_DAYS, min_periods=BREAKOUT_DAYS).max()
    return out


def _nearest_strike(strikes: np.ndarray, target: float, *, at_or_above: bool = False) -> float | None:
    if len(strikes) == 0:
        return None
    s = np.sort(strikes.astype(float))
    if at_or_above:
        above = s[s >= target - 1e-6]
        if len(above) == 0:
            return None
        return float(above[0])
    return float(s[np.argmin(np.abs(s - target))])


def prepare_calls(chain: pd.DataFrame) -> dict[pd.Timestamp, pd.DataFrame]:
    ce = chain.loc[chain["option_type"] == "CE"].copy()
    return {dt: g.set_index("strike", drop=False) for dt, g in ce.groupby("date", sort=True)}


def _bar(by_day: dict[pd.Timestamp, pd.DataFrame], day: pd.Timestamp, strike: float) -> pd.Series | None:
    g = by_day.get(day)
    if g is None or strike not in g.index:
        return None
    row = g.loc[strike]
    if isinstance(row, pd.DataFrame):
        row = row.iloc[0]
    return row


def _lot(chain: pd.DataFrame) -> int:
    lots = chain["lot_size"].dropna().unique()
    if len(lots) == 0:
        return 65
    return int(lots[0])


def run_long(
    *,
    rule: str,
    signal_dates: list[pd.Timestamp],
    strike_target,
    hold_n: int,
    stop: float,
    target: float,
    fwd: pd.DataFrame,
    by_day: dict[pd.Timestamp, pd.DataFrame],
    calendar: list[pd.Timestamp],
    qty: int,
) -> list[Trade]:
    """strike_target(signal_row, strikes_available_on_signal_and_next) -> strike or None."""
    idx = {d: i for i, d in enumerate(calendar)}
    fwd_i = fwd.set_index("date")
    trades: list[Trade] = []
    cursor = 0
    for sig in signal_dates:
        i_sig = idx.get(sig)
        if i_sig is None or i_sig + 1 >= len(calendar) or i_sig < cursor:
            continue
        entry_day = calendar[i_sig + 1]
        held_strikes = set()
        # strikes present on signal day with a usable quote, and on entry day
        g_sig = by_day.get(sig)
        g_ent = by_day.get(entry_day)
        if g_sig is None or g_ent is None:
            continue
        common = sorted(set(g_sig.index).intersection(g_ent.index))
        liquid = []
        for k in common:
            bar = g_sig.loc[k]
            if isinstance(bar, pd.DataFrame):
                bar = bar.iloc[0]
            if float(bar["volume"]) < MIN_VOL:
                continue
            if not (PREM_MIN <= float(bar["close"]) <= PREM_MAX):
                continue
            liquid.append(k)
        if not liquid:
            continue
        strike = strike_target(fwd_i.loc[sig], np.array(liquid, dtype=float))
        if strike is None:
            continue
        ent = _bar(by_day, entry_day, strike)
        if ent is None:
            continue
        ref = float(ent["open"])
        if ref <= 0:
            continue
        paid = ref + SLIP_PTS
        exit_px = None
        exit_day = None
        reason = None
        last_i = i_sig + 1
        for step in range(hold_n):
            j = i_sig + 1 + step
            if j >= len(calendar):
                break
            day = calendar[j]
            bar = _bar(by_day, day, strike)
            if bar is None:
                continue
            last_i = j
            lo = float(bar["low"])
            hi = float(bar["high"])
            stopped = lo <= ref * (1.0 - stop)
            targ = hi >= ref * (1.0 + target)
            if stopped:
                exit_px = max(ref * (1.0 - stop) - SLIP_PTS, 0.05)
                exit_day = day
                reason = "stop"
                break
            if targ:
                exit_px = ref * (1.0 + target) - SLIP_PTS
                exit_day = day
                reason = "target"
                break
            if step + 1 == hold_n:
                exit_px = max(float(bar["close"]) - SLIP_PTS, 0.05)
                exit_day = day
                reason = "time"
                break
        if exit_px is None or exit_day is None:
            # ran out of sessions; exit at last seen close
            day = calendar[last_i]
            bar = _bar(by_day, day, strike)
            if bar is None:
                continue
            exit_px = max(float(bar["close"]) - SLIP_PTS, 0.05)
            exit_day = day
            reason = "data_end"
        costs = statutory_cost(paid, qty, "BUY", entry_day.date()) + statutory_cost(
            exit_px, qty, "SELL", exit_day.date()
        )
        pnl = (exit_px - paid) * qty - costs
        debit = paid * qty
        dte = int((pd.Timestamp(CHAIN_EXPIRY) - entry_day).days)
        trades.append(
            Trade(
                rule=rule,
                signal_date=sig.date().isoformat(),
                entry_date=entry_day.date().isoformat(),
                exit_date=exit_day.date().isoformat(),
                strike=float(strike),
                short_strike=None,
                entry_px=round(paid, 4),
                exit_px=round(float(exit_px), 4),
                qty=qty,
                pnl=round(float(pnl), 2),
                ret_on_debit=round(float(pnl / debit), 6) if debit else 0.0,
                reason=reason,
                dte=dte,
                costs=round(float(costs), 2),
            )
        )
        cursor = idx[exit_day] + 1
    return trades


def run_spread(
    *,
    signal_dates: list[pd.Timestamp],
    fwd: pd.DataFrame,
    by_day: dict[pd.Timestamp, pd.DataFrame],
    calendar: list[pd.Timestamp],
    qty: int,
) -> list[Trade]:
    idx = {d: i for i, d in enumerate(calendar)}
    fwd_i = fwd.set_index("date")
    trades: list[Trade] = []
    cursor = 0
    for sig in signal_dates:
        i_sig = idx.get(sig)
        if i_sig is None or i_sig + 1 >= len(calendar) or i_sig < cursor:
            continue
        entry_day = calendar[i_sig + 1]
        g_sig = by_day.get(sig)
        g_ent = by_day.get(entry_day)
        if g_sig is None or g_ent is None:
            continue
        f = float(fwd_i.loc[sig, "fwd"])
        common = sorted(set(g_sig.index).intersection(g_ent.index))

        def ok_long(k: float) -> bool:
            bar = g_sig.loc[k]
            if isinstance(bar, pd.DataFrame):
                bar = bar.iloc[0]
            return float(bar["volume"]) >= MIN_VOL and PREM_MIN <= float(bar["close"]) <= PREM_MAX

        def ok_short(k: float) -> bool:
            bar = g_sig.loc[k]
            if isinstance(bar, pd.DataFrame):
                bar = bar.iloc[0]
            return float(bar["volume"]) >= MIN_VOL_SHORT and float(bar["close"]) >= 15.0

        longs = [k for k in common if ok_long(k)]
        shorts = [k for k in common if ok_short(k)]
        if not longs or not shorts:
            continue
        long_k = _nearest_strike(np.array(longs, dtype=float), f)
        short_k = _nearest_strike(np.array(shorts, dtype=float), f * SPREAD_SHORT_MULT, at_or_above=True)
        if long_k is None or short_k is None or short_k <= long_k:
            continue
        ent_l = _bar(by_day, entry_day, long_k)
        ent_s = _bar(by_day, entry_day, short_k)
        if ent_l is None or ent_s is None:
            continue
        # fixed hold, mark at close of the Nth session both legs exist
        exit_day = None
        ex_l = ex_s = None
        seen = 0
        for step in range(HOLD_SPREAD + 4):
            j = i_sig + 1 + step
            if j >= len(calendar):
                break
            day = calendar[j]
            bl = _bar(by_day, day, long_k)
            bs = _bar(by_day, day, short_k)
            if bl is None or bs is None:
                continue
            seen += 1
            if seen == 1:
                continue  # entry day; wait until the hold window completes
            if seen >= HOLD_SPREAD:
                exit_day = day
                ex_l, ex_s = bl, bs
                break
        if exit_day is None or ex_l is None or ex_s is None:
            continue
        paid = (float(ent_l["open"]) + SLIP_PTS) - (float(ent_s["open"]) - SLIP_PTS)
        received = (float(ex_l["close"]) - SLIP_PTS) - (float(ex_s["close"]) + SLIP_PTS)
        if paid <= 1.0:
            continue
        costs = (
            statutory_cost(float(ent_l["open"]) + SLIP_PTS, qty, "BUY", entry_day.date())
            + statutory_cost(max(float(ent_s["open"]) - SLIP_PTS, 0.05), qty, "SELL", entry_day.date())
            + statutory_cost(max(float(ex_l["close"]) - SLIP_PTS, 0.05), qty, "SELL", exit_day.date())
            + statutory_cost(max(float(ex_s["close"]) + SLIP_PTS, 0.05), qty, "BUY", exit_day.date())
        )
        pnl = (received - paid) * qty - costs
        dte = int((pd.Timestamp(CHAIN_EXPIRY) - entry_day).days)
        trades.append(
            Trade(
                rule="debit_spread_trend",
                signal_date=sig.date().isoformat(),
                entry_date=entry_day.date().isoformat(),
                exit_date=exit_day.date().isoformat(),
                strike=float(long_k),
                short_strike=float(short_k),
                entry_px=round(float(paid), 4),
                exit_px=round(float(received), 4),
                qty=qty,
                pnl=round(float(pnl), 2),
                ret_on_debit=round(float(pnl / (paid * qty)), 6),
                reason="time",
                dte=dte,
                costs=round(float(costs), 2),
            )
        )
        cursor = idx[exit_day] + 1
    return trades


def summarize(trades: list[Trade], split: str) -> dict:
    if split == "is":
        rows = [t for t in trades if pd.Timestamp(t.entry_date) < SPLIT]
    elif split == "oos":
        rows = [t for t in trades if pd.Timestamp(t.entry_date) >= SPLIT]
    else:
        rows = list(trades)
    if not rows:
        return {
            "split": split,
            "n": 0,
            "total_inr": 0.0,
            "avg_inr": 0.0,
            "median_inr": 0.0,
            "win_rate": None,
            "profit_factor": None,
            "max_dd_inr": 0.0,
            "avg_ret_on_debit": None,
            "total_without_best": None,
            "best_trade_inr": None,
            "worst_trade_inr": None,
        }
    pnl = np.array([t.pnl for t in rows], dtype=float)
    wins = pnl[pnl > 0].sum()
    losses = -pnl[pnl < 0].sum()
    if losses > 0:
        pf = float(wins / losses)
    elif wins > 0:
        pf = None  # undefined, no losing trade
    else:
        pf = 0.0
    equity = np.cumsum(pnl)
    peak = np.maximum.accumulate(equity)
    dd = float((equity - peak).min())
    order = np.argsort(pnl)
    without_best = float(pnl[order[:-1]].sum()) if len(pnl) > 1 else 0.0
    return {
        "split": split,
        "n": int(len(rows)),
        "total_inr": round(float(pnl.sum()), 2),
        "avg_inr": round(float(pnl.mean()), 2),
        "median_inr": round(float(np.median(pnl)), 2),
        "win_rate": round(float((pnl > 0).mean()), 4),
        "profit_factor": None if pf is None else round(pf, 4),
        "max_dd_inr": round(dd, 2),
        "avg_ret_on_debit": round(float(np.mean([t.ret_on_debit for t in rows])), 6),
        "total_without_best": round(without_best, 2),
        "best_trade_inr": round(float(pnl.max()), 2),
        "worst_trade_inr": round(float(pnl.min()), 2),
    }


def selectable(summary_is: dict) -> bool:
    pf = summary_is["profit_factor"]
    return (
        summary_is["n"] >= 12
        and summary_is["total_inr"] > 0
        and pf is not None
        and pf >= 1.1
        and (summary_is["total_without_best"] or 0) > 0
    )


def holdout_accepts(summary_oos: dict) -> bool:
    return (
        summary_oos["n"] >= 8
        and summary_oos["total_inr"] > 0
        and (summary_oos["total_without_best"] or 0) > 0
        and summary_oos["profit_factor"] is not None
        and summary_oos["profit_factor"] >= 1.1
    )


def signal_mask(fwd: pd.DataFrame) -> dict[str, list[pd.Timestamp]]:
    f = fwd.dropna(subset=["sma_slow"]).copy()
    trend = f.loc[(f["fwd"] > f["sma_fast"]) & (f["sma_fast"] > f["sma_slow"]), "date"]
    pull = f.dropna(subset=["ret_pull"])
    pull = pull.loc[(pull["fwd"] > pull["sma_slow"]) & (pull["ret_pull"] <= PULLBACK_RET), "date"]
    br = f.dropna(subset=["hi_break"])
    br = br.loc[br["fwd"] >= br["hi_break"] - 1e-6, "date"]
    # control: every HOLD_CONTROL-th session after the slow SMA exists, independent of price
    slow_dates = list(f["date"])
    control = slow_dates[::HOLD_CONTROL]
    return {
        "trend_atm": list(trend),
        "pullback_atm": list(pull),
        "breakout_otm": list(br),
        "debit_spread_trend": list(trend),
        "control_always_atm": control,
    }


def atm_target(row: pd.Series, strikes: np.ndarray) -> float | None:
    return _nearest_strike(strikes, float(row["fwd"]))


def otm_target(row: pd.Series, strikes: np.ndarray) -> float | None:
    return _nearest_strike(strikes, float(row["fwd"]) * OTM_MULT, at_or_above=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--forward-only", action="store_true", help="Print the synthetic forward and exit")
    parser.add_argument("--bars", type=Path, default=BARS_PATH)
    args = parser.parse_args()

    chain = load_chain(args.bars)
    fwd = synthetic_forward(chain)
    if args.forward_only:
        rets = fwd["fwd"].pct_change().dropna()
        print(
            json.dumps(
                {
                    "n_days": int(len(fwd)),
                    "first": fwd["date"].iloc[0].date().isoformat(),
                    "last": fwd["date"].iloc[-1].date().isoformat(),
                    "fwd_first": round(float(fwd["fwd"].iloc[0]), 2),
                    "fwd_last": round(float(fwd["fwd"].iloc[-1]), 2),
                    "fwd_min": round(float(fwd["fwd"].min()), 2),
                    "fwd_max": round(float(fwd["fwd"].max()), 2),
                    "median_pairs": int(fwd["n_pairs"].median()),
                    "min_pairs": int(fwd["n_pairs"].min()),
                    "daily_ret_std": round(float(rets.std()), 5),
                    "worst_day": round(float(rets.min()), 5),
                    "best_day": round(float(rets.max()), 5),
                    "abs_ret_gt_4pct": int((rets.abs() > 0.04).sum()),
                },
                indent=2,
            )
        )
        return

    by_day = prepare_calls(chain)
    calendar = sorted(by_day)
    qty = _lot(chain)
    masks = signal_mask(fwd)
    specs = {
        "trend_atm": dict(strike_target=atm_target, hold_n=HOLD_TREND, stop=STOP_TREND, target=TGT_TREND),
        "pullback_atm": dict(
            strike_target=atm_target, hold_n=HOLD_PULLBACK, stop=STOP_PULLBACK, target=TGT_PULLBACK
        ),
        "breakout_otm": dict(
            strike_target=otm_target, hold_n=HOLD_BREAKOUT, stop=STOP_BREAKOUT, target=TGT_BREAKOUT
        ),
        "control_always_atm": dict(
            strike_target=atm_target, hold_n=HOLD_CONTROL, stop=0.99, target=9.99
        ),
    }
    books: dict[str, list[Trade]] = {}
    for name, spec in specs.items():
        books[name] = run_long(
            rule=name,
            signal_dates=masks[name],
            fwd=fwd,
            by_day=by_day,
            calendar=calendar,
            qty=qty,
            **spec,
        )
    books["debit_spread_trend"] = run_spread(
        signal_dates=masks["debit_spread_trend"],
        fwd=fwd,
        by_day=by_day,
        calendar=calendar,
        qty=qty,
    )

    # control uses very wide barriers so exits are time stops only
    report_rules = ["trend_atm", "pullback_atm", "breakout_otm", "debit_spread_trend"]
    results = []
    for name in report_rules + ["control_always_atm"]:
        results.append(
            {
                "rule": name,
                "selectable": name in report_rules,
                "is": summarize(books[name], "is"),
                "oos": summarize(books[name], "oos"),
                "all": summarize(books[name], "all"),
            }
        )

    eligible = [r for r in results if r["selectable"] and selectable(r["is"])]
    eligible.sort(key=lambda r: r["is"]["profit_factor"], reverse=True)
    chosen = eligible[0]["rule"] if eligible else None
    chosen_oos = next((r["oos"] for r in results if r["rule"] == chosen), None)
    accepted = bool(chosen and chosen_oos and holdout_accepts(chosen_oos))

    # regime context, not a strategy
    def _win_ret(start: pd.Timestamp, end: pd.Timestamp) -> float | None:
        sl = fwd.loc[(fwd["date"] >= start) & (fwd["date"] <= end), "fwd"]
        if len(sl) < 2:
            return None
        return round(float(sl.iloc[-1] / sl.iloc[0] - 1.0), 4)

    payload = {
        "chain": CHAIN_EXPIRY,
        "lot_size": qty,
        "split": SPLIT.date().isoformat(),
        "slip_points": SLIP_PTS,
        "min_volume": MIN_VOL,
        "forward": {
            "first": fwd["date"].iloc[0].date().isoformat(),
            "last": fwd["date"].iloc[-1].date().isoformat(),
            "first_level": round(float(fwd["fwd"].iloc[0]), 2),
            "last_level": round(float(fwd["fwd"].iloc[-1]), 2),
            "return_full": _win_ret(fwd["date"].iloc[0], fwd["date"].iloc[-1]),
            "return_is": _win_ret(fwd["date"].iloc[0], SPLIT - pd.Timedelta(days=1)),
            "return_oos": _win_ret(SPLIT, fwd["date"].iloc[-1]),
        },
        "selection_rule": (
            "Among trend_atm, pullback_atm, breakout_otm, debit_spread_trend, "
            "pick the highest in-sample profit factor with n>=12, net INR>0, "
            "PF>=1.1, and net still >0 after dropping the best trade. "
            "Accept only if the holdout also has n>=8, net>0, PF>=1.1, "
            "and stays positive without its best trade. "
            "control_always_atm is the no-filter baseline and is not selectable."
        ),
        "chosen_by_insample": chosen,
        "holdout_accepts": accepted,
        "rules": results,
        "trades": {name: [asdict(t) for t in rows] for name, rows in books.items()},
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(payload, indent=2))
    brief = {
        "chosen_by_insample": chosen,
        "holdout_accepts": accepted,
        "forward": payload["forward"],
        "rules": [
            {
                "rule": r["rule"],
                "is_n": r["is"]["n"],
                "is_inr": r["is"]["total_inr"],
                "is_pf": r["is"]["profit_factor"],
                "is_without_best": r["is"]["total_without_best"],
                "oos_n": r["oos"]["n"],
                "oos_inr": r["oos"]["total_inr"],
                "oos_pf": r["oos"]["profit_factor"],
                "oos_without_best": r["oos"]["total_without_best"],
                "oos_max_dd": r["oos"]["max_dd_inr"],
                "oos_win": r["oos"]["win_rate"],
            }
            for r in results
        ],
    }
    print(json.dumps(brief, indent=2))
    print("wrote", OUT_PATH)


if __name__ == "__main__":
    main()
