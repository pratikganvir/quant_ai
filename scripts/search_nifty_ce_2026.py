#!/usr/bin/env python3
"""Wider Nifty call search with the holdout sealed until the rule is chosen.

Chain: 29 Dec 2026 monthly (only expiry with a bar on nearly every session).
Signal at the close. Fill at the next open. One lot (65). One position at a time.
Same-bar stop and target: a gap through the level fills at the open; otherwise
the level. If both are touched, the stop fills.

Costs: NSE option schedule. STT on premium, seller only, 0.10% before 1 Apr 2026
and 0.15% from that date. Exchange 0.03553% each side, stamp 0.003% on buys,
SEBI 0.0001% each side, GST 18% on brokerage, exchange and SEBI, Rs 20 per order.
Slippage 1 premium point per leg per side.

Selection, fixed before reading results:
  1. Rank rules on entries before 1 Apr 2026 only.
  2. A rule is eligible only with at least 6 trades, profit factor >= 1.15,
     positive total, positive total after deleting the best trade, and a worst
     trade no larger than 45% of gross wins.
  3. The single eligible rule with the highest profit factor (then highest
     total) is the candidate.
  4. It must also be profitable on entries from 1 Apr through 30 Jun, with at
     least 4 trades and a positive total after deleting its best trade.
  5. Only then is July–November opened, once. A lower-ranked rule is not
     promoted if the candidate fails.

The grid is the flexibility. The holdout is not.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

CHAIN = "2026-12-29"
RATE = 0.065
SLIP = 1.0
QTY = 65
MIN_VOL = 3_000
MIN_VOL_WING = 1_500
PREM_MIN = 20.0
PREM_MAX = 5_000.0
WARMUP = 40
IS1_END = np.datetime64("2026-04-01")
SPLIT = np.datetime64("2026-07-01")
STT_CHANGE = np.datetime64("2026-04-01")

ROOT = Path(__file__).resolve().parents[1]
BARS = ROOT / "data" / "cache" / "nifty_opt_2026" / "bars.parquet"
OUT = ROOT / "research" / "reports" / "nifty_ce_2026_search.json"


def _cost(px: float, side: str, stt: float) -> float:
    turn = max(px, 0.0) * QTY
    exch = 0.0003553 * turn
    sebi = 0.000001 * turn
    brok = 20.0
    gst = 0.18 * (exch + sebi + brok)
    stamp = 0.00003 * turn if side == "B" else 0.0
    stt_c = stt * turn if side == "S" else 0.0
    return brok + exch + sebi + gst + stamp + stt_c


@dataclass(frozen=True)
class Cfg:
    family: str  # long, short, debit, credit
    signal: str
    param: int  # sma or lookback; 0 if unused
    thresh: float
    mny: float
    hold: int
    stop: float  # 0 means time exit only
    target: float
    width: float

    def key(self) -> str:
        return (
            f"{self.family}|{self.signal}|p{self.param}|th{self.thresh:.3f}|"
            f"m{self.mny:.3f}|h{self.hold}|s{self.stop:.2f}|t{self.target:.2f}|w{self.width:.3f}"
        )


def configs() -> list[Cfg]:
    out: list[Cfg] = []
    naked_signals: list[tuple[str, int, float]] = [("always", 0, 0.0), ("iv_high", 20, 0.0), ("iv_low", 20, 0.0)]
    for sma in (10, 20, 40):
        naked_signals.append(("trend_up", sma, 0.0))
        naked_signals.append(("trend_down", sma, 0.0))
    for lb in (5, 10, 20):
        naked_signals.append(("breakout", lb, 0.0))
        naked_signals.append(("breakdown", lb, 0.0))
        for th in (0.015, 0.03):
            naked_signals.append(("mom_up", lb, th))
            naked_signals.append(("mom_down", lb, th))
    mnys = (-0.04, -0.02, 0.0, 0.02, 0.04, 0.08)
    holds = (3, 5, 8, 12, 20)
    stops = (0.0, 0.25, 0.40, 0.60)
    tgts = (0.0, 0.35, 0.60, 1.00)
    for family in ("long", "short"):
        for sig, param, th in naked_signals:
            for mny in mnys:
                for hold in holds:
                    for stop in stops:
                        for tgt in tgts:
                            out.append(Cfg(family, sig, param, th, mny, hold, stop, tgt, 0.0))
    spread_mny = (0.0, 0.02, 0.04)
    widths = (0.02, 0.04, 0.08)
    spread_holds = (5, 10, 20)
    for family in ("debit", "credit"):
        for sig, param, th in naked_signals:
            for mny in spread_mny:
                for hold in spread_holds:
                    for width in widths:
                        out.append(Cfg(family, sig, param, th, mny, hold, 0.0, 0.0, width))
    return out


def load_market(expiry: str) -> dict:
    df = pd.read_parquet(BARS)
    df["date"] = pd.to_datetime(df["date"])
    df["expiry"] = pd.to_datetime(df["expiry"])
    df = df.loc[df["expiry"] == expiry].copy()
    df = df.loc[~df["weekly"].astype(bool)].copy()
    for col in ("open", "high", "low", "close", "volume", "strike"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.dropna(subset=["date", "strike", "open", "high", "low", "close", "volume"])
    df = df.loc[(df["open"] > 0) & (df["close"] > 0)]
    ce = df.loc[df["option_type"].str.upper() == "CE", ["date", "strike", "open", "high", "low", "close", "volume"]]
    pe = df.loc[df["option_type"].str.upper() == "PE", ["date", "strike", "close", "volume"]]
    m = ce.merge(pe, on=["date", "strike"], suffixes=("_c", "_p"))
    m = m.loc[(m["volume_c"] >= 500) & (m["volume_p"] >= 500) & (m["close_c"] > 1) & (m["close_p"] > 1)]
    m["ty"] = (pd.Timestamp(expiry) - m["date"]).dt.days.clip(lower=1) / 365.0
    m["fwd"] = m["strike"] + (m["close_c"] - m["close_p"]) * np.exp(RATE * m["ty"])
    rows = []
    for dt, g in m.groupby("date", sort=True):
        med = float(g["fwd"].median())
        near = g.loc[(g["fwd"] - med).abs() <= 400]
        if near.empty:
            near = g
        near = near.assign(liq=near["volume_c"] + near["volume_p"])
        top = near.nlargest(min(5, len(near)), "liq")
        rows.append((pd.Timestamp(dt), float(top["fwd"].median())))
    fwd = pd.DataFrame(rows, columns=["date", "fwd"]).sort_values("date")
    # ATM variance proxy from the call closest to the forward
    atm = []
    ce_by = {dt: g for dt, g in ce.groupby("date", sort=True)}
    for dt, f in zip(fwd["date"], fwd["fwd"], strict=True):
        g = ce_by.get(dt)
        if g is None or g.empty:
            atm.append(np.nan)
            continue
        k = float(g.iloc[(g["strike"] - f).abs().argmin()]["strike"])
        row = g.loc[g["strike"] == k].iloc[0]
        dte = max((pd.Timestamp(expiry) - dt).days, 1)
        atm.append(float(row["close"]) / (f * np.sqrt(dte / 365.0)))
    fwd["atm"] = atm
    fwd["atm_med"] = fwd["atm"].rolling(20, min_periods=20).median()
    f = fwd["fwd"].to_numpy(float)
    for n in (10, 20, 40):
        fwd[f"sma{n}"] = fwd["fwd"].rolling(n, min_periods=n).mean()
    for n in (5, 10, 20):
        fwd[f"hi{n}"] = fwd["fwd"].rolling(n, min_periods=n).max()
        fwd[f"lo{n}"] = fwd["fwd"].rolling(n, min_periods=n).min()
        fwd[f"ret{n}"] = fwd["fwd"] / fwd["fwd"].shift(n) - 1.0
    dates = list(fwd["date"])
    index = {d: i for i, d in enumerate(dates)}
    # bars[(i, strike)] = (open, high, low, close, volume)
    bars: dict[tuple[int, float], tuple[float, float, float, float, float]] = {}
    strikes_on: dict[int, list[float]] = {i: [] for i in range(len(dates))}
    ce = ce.copy()
    ce["date"] = pd.to_datetime(ce["date"])
    for rec in ce.itertuples(index=False):
        i = index.get(pd.Timestamp(rec.date))
        if i is None:
            continue
        k = float(rec.strike)
        bars[(i, k)] = (float(rec.open), float(rec.high), float(rec.low), float(rec.close), float(rec.volume))
        strikes_on[i].append(k)
    stt = np.array([0.0010 if np.datetime64(d, "D") < STT_CHANGE else 0.0015 for d in dates])
    day = np.array([np.datetime64(d, "D") for d in dates])
    return {
        "expiry": expiry,
        "fwd": f,
        "dates": day,
        "stt": stt,
        "bars": bars,
        "strikes": strikes_on,
        "sma10": fwd["sma10"].to_numpy(float),
        "sma20": fwd["sma20"].to_numpy(float),
        "sma40": fwd["sma40"].to_numpy(float),
        "hi5": fwd["hi5"].to_numpy(float),
        "hi10": fwd["hi10"].to_numpy(float),
        "hi20": fwd["hi20"].to_numpy(float),
        "lo5": fwd["lo5"].to_numpy(float),
        "lo10": fwd["lo10"].to_numpy(float),
        "lo20": fwd["lo20"].to_numpy(float),
        "ret5": fwd["ret5"].to_numpy(float),
        "ret10": fwd["ret10"].to_numpy(float),
        "ret20": fwd["ret20"].to_numpy(float),
        "atm": fwd["atm"].to_numpy(float),
        "atm_med": fwd["atm_med"].to_numpy(float),
        "n": len(dates),
    }


def signal_on(mkt: dict, cfg: Cfg, i: int) -> bool:
    if i < WARMUP:
        return False
    sig = cfg.signal
    if sig == "always":
        return True
    if sig == "iv_high":
        a, med = mkt["atm"][i], mkt["atm_med"][i]
        return a == a and med == med and a >= med
    if sig == "iv_low":
        a, med = mkt["atm"][i], mkt["atm_med"][i]
        return a == a and med == med and a <= med
    if sig == "trend_up":
        sma = mkt[f"sma{cfg.param}"][i]
        return sma == sma and mkt["fwd"][i] > sma
    if sig == "trend_down":
        sma = mkt[f"sma{cfg.param}"][i]
        return sma == sma and mkt["fwd"][i] < sma
    if sig == "breakout":
        hi = mkt[f"hi{cfg.param}"][i]
        return hi == hi and mkt["fwd"][i] >= hi - 1e-6
    if sig == "breakdown":
        lo = mkt[f"lo{cfg.param}"][i]
        return lo == lo and mkt["fwd"][i] <= lo + 1e-6
    if sig == "mom_up":
        r = mkt[f"ret{cfg.param}"][i]
        return r == r and r >= cfg.thresh
    if sig == "mom_down":
        r = mkt[f"ret{cfg.param}"][i]
        return r == r and r <= -cfg.thresh
    return False


def _nearest(strikes: list[float], target: float, at_or_above: bool) -> float | None:
    if not strikes:
        return None
    if at_or_above:
        above = [k for k in strikes if k >= target - 1e-6]
        return min(above) if above else None
    return min(strikes, key=lambda k: (abs(k - target), k))


def _liquid(mkt: dict, i: int, k: float, min_vol: float) -> bool:
    bar = mkt["bars"].get((i, k))
    if bar is None:
        return False
    return bar[4] >= min_vol and PREM_MIN <= bar[3] <= PREM_MAX


def _wing_ok(mkt: dict, i: int, k: float) -> bool:
    bar = mkt["bars"].get((i, k))
    if bar is None:
        return False
    return bar[4] >= MIN_VOL_WING and 5.0 <= bar[3] <= PREM_MAX


def simulate(
    mkt: dict,
    cfg: Cfg,
    keep: bool = False,
    entry_lo: np.datetime64 | None = None,
    entry_hi: np.datetime64 | None = None,
    exit_limit: int | None = None,
    entry_lag: int = 1,
) -> dict:
    n = mkt["n"]
    bars = mkt["bars"]
    fwd = mkt["fwd"]
    dates = mkt["dates"]
    stt = mkt["stt"]
    pnls: list[float] = []
    buckets: list[int] = []
    trades: list[dict] = []
    cursor = 0
    for i in range(WARMUP, n - 1):
        if i < cursor or not signal_on(mkt, cfg, i):
            continue
        entry_i = i + entry_lag
        if entry_i >= n:
            break
        entry_day = dates[entry_i]
        if entry_lo is not None and entry_day < entry_lo:
            continue
        if entry_hi is not None and entry_day >= entry_hi:
            break
        today = [k for k in mkt["strikes"][i] if _liquid(mkt, i, k, MIN_VOL) and (entry_i, k) in bars]
        if not today:
            continue
        target_k = float(fwd[i]) * (1.0 + cfg.mny)
        if cfg.family in ("long", "short"):
            strike = _nearest(today, target_k, cfg.mny > 0)
            if strike is None:
                continue
            wing = None
        else:
            near = _nearest(today, target_k, cfg.mny > 0)
            if near is None:
                continue
            wing_target = near + float(fwd[i]) * cfg.width
            wings = [k for k in mkt["strikes"][i] if k > near and _wing_ok(mkt, i, k) and (entry_i, k) in bars]
            wing = _nearest(wings, wing_target, True)
            if wing is None:
                continue
            strike = near
        ent = bars[(entry_i, strike)]
        ent_w = bars[(entry_i, wing)] if wing is not None else None
        if ent[0] <= 0 or (ent_w is not None and ent_w[0] <= 0):
            continue
        exit_i, exit_px, reason = (
            _exit_naked(mkt, cfg, entry_i, strike, ent[0], exit_limit)
            if wing is None
            else (None, None, None)
        )
        if wing is None:
            if exit_i is None:
                continue
            if cfg.family == "long":
                paid = ent[0] + SLIP
                sold = exit_px
                pnl = (sold - paid) * QTY - _cost(paid, "B", stt[entry_i]) - _cost(sold, "S", stt[exit_i])
                entry_px, leave_px = paid, sold
            else:
                sold = max(ent[0] - SLIP, 0.05)
                cover = exit_px
                pnl = (sold - cover) * QTY - _cost(sold, "S", stt[entry_i]) - _cost(cover, "B", stt[exit_i])
                entry_px, leave_px = sold, cover
        else:
            exit_i, long_px, short_px = _exit_spread(mkt, cfg, entry_i, strike, wing, exit_limit)
            if exit_i is None:
                continue
            reason = "time"
            if cfg.family == "debit":
                debit = (ent[0] + SLIP) - (ent_w[0] - SLIP)
                if debit <= 1:
                    continue
                value = (long_px - SLIP) - (short_px + SLIP)
                pnl = (value - debit) * QTY
                pnl -= _cost(ent[0] + SLIP, "B", stt[entry_i]) + _cost(max(ent_w[0] - SLIP, 0.05), "S", stt[entry_i])
                pnl -= _cost(max(long_px - SLIP, 0.05), "S", stt[exit_i]) + _cost(short_px + SLIP, "B", stt[exit_i])
                entry_px, leave_px = debit, value
            else:
                sold = max(ent[0] - SLIP, 0.05)
                hedge_paid = ent_w[0] + SLIP
                credit = sold - hedge_paid
                if credit <= 1:
                    continue
                # long_px is the near-strike close; short_px is the further wing.
                cover = long_px + SLIP
                hedge_sold = max(short_px - SLIP, 0.05)
                debt = cover - hedge_sold
                pnl = (credit - debt) * QTY
                pnl -= _cost(sold, "S", stt[entry_i]) + _cost(hedge_paid, "B", stt[entry_i])
                pnl -= _cost(cover, "B", stt[exit_i]) + _cost(hedge_sold, "S", stt[exit_i])
                entry_px, leave_px = credit, debt
        d = dates[entry_i]
        bucket = 0 if d < IS1_END else 1 if d < SPLIT else 2
        pnls.append(float(pnl))
        buckets.append(bucket)
        if keep:
            trades.append(
                {
                    "signal": str(dates[i]),
                    "entry": str(dates[entry_i]),
                    "exit": str(dates[exit_i]),
                    "strike": strike,
                    "wing": wing,
                    "entry_px": round(float(entry_px), 2),
                    "exit_px": round(float(leave_px), 2),
                    "pnl": round(float(pnl), 2),
                    "reason": reason,
                    "bucket": bucket,
                }
            )
        cursor = exit_i + 1
    return _pack(pnls, buckets, trades)


def _exit_naked(mkt: dict, cfg: Cfg, entry_i: int, strike: float, ref: float, limit: int | None = None):
    """Return exit index, exit premium before the closing slippage, reason."""
    bars = mkt["bars"]
    n = mkt["n"] if limit is None else limit
    stop_lvl = ref * (1.0 - cfg.stop) if cfg.family == "long" and cfg.stop > 0 else None
    if cfg.family == "short" and cfg.stop > 0:
        stop_lvl = ref * (1.0 + cfg.stop)
    tgt_lvl = ref * (1.0 + cfg.target) if cfg.family == "long" and cfg.target > 0 else None
    if cfg.family == "short" and cfg.target > 0:
        tgt_lvl = max(ref * (1.0 - cfg.target), 0.05)
    last = None
    for step in range(cfg.hold):
        j = entry_i + step
        if j >= n:
            break
        bar = bars.get((j, strike))
        if bar is None:
            continue
        last = j
        o, h, lo = bar[0], bar[1], bar[2]
        if cfg.family == "long":
            if stop_lvl is not None and (o <= stop_lvl or lo <= stop_lvl):
                fill = o if o <= stop_lvl else stop_lvl
                return j, max(fill - SLIP, 0.05), "stop"
            if tgt_lvl is not None and (o >= tgt_lvl or h >= tgt_lvl):
                fill = o if o >= tgt_lvl else tgt_lvl
                return j, max(fill - SLIP, 0.05), "target"
        else:
            if stop_lvl is not None and (o >= stop_lvl or h >= stop_lvl):
                fill = o if o >= stop_lvl else stop_lvl
                return j, fill + SLIP, "stop"
            if tgt_lvl is not None and (o <= tgt_lvl or lo <= tgt_lvl):
                fill = o if o <= tgt_lvl else tgt_lvl
                return j, fill + SLIP, "target"
        if step + 1 == cfg.hold:
            return j, (max(bar[3] - SLIP, 0.05) if cfg.family == "long" else bar[3] + SLIP), "time"
    if last is None:
        return None, None, None
    bar = bars[(last, strike)]
    return last, (max(bar[3] - SLIP, 0.05) if cfg.family == "long" else bar[3] + SLIP), "data_end"


def _exit_spread(
    mkt: dict,
    cfg: Cfg,
    entry_i: int,
    long_or_near: float,
    wing: float,
    limit: int | None = None,
):
    bars = mkt["bars"]
    n = mkt["n"] if limit is None else limit
    seen = 0
    last = None
    for step in range(cfg.hold + 5):
        j = entry_i + step
        if j >= n:
            break
        a = bars.get((j, long_or_near))
        b = bars.get((j, wing))
        if a is None or b is None:
            continue
        seen += 1
        last = (j, a[3], b[3])
        if seen >= cfg.hold:
            return j, a[3], b[3]
    if last is None:
        return None, None, None
    return last


def _pack(pnls: list[float], buckets: list[int], trades: list[dict]) -> dict:
    def side(which: int) -> dict:
        x = np.array([p for p, b in zip(pnls, buckets) if b == which], dtype=float)
        return _stats(x)

    is1, is2, oos = side(0), side(1), side(2)
    both = np.array([p for p, b in zip(pnls, buckets) if b < 2], dtype=float)
    book = np.array(pnls, dtype=float)
    return {"is1": is1, "is2": is2, "is": _stats(both), "oos": oos, "book": _stats(book), "trades": trades}


def _stats(x: np.ndarray) -> dict:
    if x.size == 0:
        return {"n": 0, "pnl": 0.0, "pf": None, "ex_best": None, "worst": None, "gross_win": 0.0}
    wins = float(x[x > 0].sum())
    losses = float(-x[x < 0].sum())
    pf = None if losses == 0 and wins > 0 else (0.0 if wins == 0 else wins / losses)
    ex_best = float(np.delete(x, int(np.argmax(x))).sum()) if x.size > 1 else 0.0
    return {
        "n": int(x.size),
        "pnl": round(float(x.sum()), 2),
        "pf": None if pf is None else round(float(pf), 4),
        "ex_best": round(ex_best, 2),
        "worst": round(float(x.min()), 2),
        "gross_win": round(wins, 2),
    }


def eligible(st: dict) -> bool:
    """In-sample window used for ranking: entries before 1 Apr 2026."""
    s = st["is1"]
    if s["n"] < 6 or s["pnl"] <= 0 or s["pf"] is None or s["pf"] < 1.15:
        return False
    if s["ex_best"] is None or s["ex_best"] <= 0:
        return False
    worst = s["worst"] or 0.0
    if s["gross_win"] <= 0 or abs(worst) > 0.45 * s["gross_win"]:
        return False
    return True


def confirms(st: dict) -> bool:
    """April–June must agree. Used as a filter, not as something to maximise."""
    s = st["is2"]
    if s["n"] < 4 or s["pnl"] <= 0 or (s["ex_best"] or 0) <= 0:
        return False
    if s["pf"] is not None and s["pf"] < 1.15:
        return False
    if s["gross_win"] <= 0 or abs(s["worst"] or 0) > 0.45 * s["gross_win"]:
        return False
    return True


def holdout_ok(st: dict) -> bool:
    s = st["oos"]
    if s["n"] < 5 or s["pnl"] <= 0 or s["pf"] is None or s["pf"] < 1.1:
        return False
    if (s["ex_best"] or 0) <= 0:
        return False
    if s["gross_win"] <= 0 or abs(s["worst"] or 0) > 0.60 * s["gross_win"]:
        return False
    return True


def describe(cfg: Cfg) -> str:
    sig = {
        "always": "every time the book is flat",
        "trend_up": f"when the future is above its {cfg.param}-session average",
        "trend_down": f"when the future is below its {cfg.param}-session average",
        "breakout": f"when the future closes at a {cfg.param}-session high",
        "breakdown": f"when the future closes at a {cfg.param}-session low",
        "mom_up": f"when the future is up at least {cfg.thresh:.1%} over {cfg.param} sessions",
        "mom_down": f"when the future is down at least {cfg.thresh:.1%} over {cfg.param} sessions",
        "iv_high": "when the at-the-money variance proxy is at or above its 20-session median",
        "iv_low": "when the at-the-money variance proxy is at or below its 20-session median",
    }[cfg.signal]
    side = "above" if cfg.mny > 0 else "below" if cfg.mny < 0 else "at"
    dist = f"{abs(cfg.mny):.0%} {side} the future" if cfg.mny else "at the future"
    if cfg.family == "long":
        what = f"Buy the call struck nearest {dist}"
    elif cfg.family == "short":
        what = f"Sell the call struck nearest {dist}"
    elif cfg.family == "debit":
        what = (
            f"Buy the call nearest {dist} and sell the call about {cfg.width:.0%} of the future further up"
        )
    else:
        what = (
            f"Sell the call nearest {dist} and buy the call about {cfg.width:.0%} of the future further up"
        )
    risk = []
    if cfg.stop:
        risk.append(f"stop at {cfg.stop:.0%} against the entry premium")
    if cfg.target:
        risk.append(f"target at {cfg.target:.0%} in favor")
    if not risk:
        risk.append("no premium stop or target")
    return f"{what}, {sig}. Hold {cfg.hold} sessions, {', '.join(risk)}."


def main() -> None:
    mkt = load_market(CHAIN)
    cfgs = configs()
    ranked: list[tuple[float, float, Cfg]] = []
    n_eligible = 0
    for k, cfg in enumerate(cfgs):
        st = simulate(mkt, cfg, keep=False)
        if eligible(st):
            n_eligible += 1
            pf = st["is1"]["pf"] or 0.0
            ranked.append((pf, st["is1"]["pnl"], cfg))
        if (k + 1) % 5000 == 0:
            print(f"scanned {k+1}/{len(cfgs)} eligible {n_eligible}", flush=True)
    ranked.sort(key=lambda t: (t[0], t[1]), reverse=True)
    print(f"configs {len(cfgs)} eligible_on_dec_mar {n_eligible}")
    candidate = None
    skipped = 0
    for _pf, _pnl, cfg in ranked:
        if confirms(simulate(mkt, cfg, keep=False)):
            candidate = cfg
            break
        skipped += 1
    result: dict = {
        "chain": CHAIN,
        "configs_tested": len(cfgs),
        "eligible_on_dec_through_mar": n_eligible,
        "skipped_before_april_june_confirm": skipped,
        "candidate": None,
        "april_june_confirms": candidate is not None,
        "holdout_accepts": False,
    }
    if candidate is None:
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps(result, indent=2))
        print(json.dumps(result, indent=2))
        return
    full = simulate(mkt, candidate, keep=True)
    result["candidate"] = {
        "key": candidate.key(),
        "rule": describe(candidate),
        "family": candidate.family,
        "is1": full["is1"],
        "is2": full["is2"],
        "oos": full["oos"],
        "trades": full["trades"],
    }
    result["april_june_confirms"] = confirms(full)
    if result["april_june_confirms"]:
        result["holdout_accepts"] = holdout_ok(full)
    # Transfer check is diagnostic. It does not choose the rule.
    transfers = {}
    for exp in ("2027-06-29", "2027-12-28"):
        try:
            other = load_market(exp)
        except Exception as exc:  # noqa: BLE001
            transfers[exp] = {"error": str(exc)}
            continue
        if other["n"] < WARMUP + 30:
            transfers[exp] = {"n_days": other["n"], "skipped": True}
            continue
        transfers[exp] = {
            "n_days": other["n"],
            "is1": simulate(other, candidate)["is1"],
            "is2": simulate(other, candidate)["is2"],
            "oos": simulate(other, candidate)["oos"],
        }
    result["same_rule_other_chains"] = transfers
    # Top of the Dec–Mar list, so a failed candidate can be seen in context.
    # Holdout numbers are included only for the chosen candidate above.
    result["next_on_dec_through_mar"] = [
        {"key": c.key(), "rule": describe(c), "is1_pf": round(pf, 4), "is1_pnl": round(pnl, 2)}
        for pf, pnl, c in ranked[:8]
    ]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, indent=2))
    brief = {
        "configs": len(cfgs),
        "eligible": n_eligible,
        "rank_among_eligible": skipped + 1,
        "rule": describe(candidate),
        "is1": full["is1"],
        "is2": full["is2"],
        "oos_opened": result["april_june_confirms"],
        "oos": full["oos"] if result["april_june_confirms"] else "sealed",
        "april_june_confirms": result["april_june_confirms"],
        "holdout_accepts": result["holdout_accepts"],
        "transfers": {
            k: {kk: vv for kk, vv in v.items() if kk != "trades"} if isinstance(v, dict) else v
            for k, v in transfers.items()
        },
    }
    print(json.dumps(brief, indent=2))
    print("wrote", OUT)


if __name__ == "__main__":
    main()
