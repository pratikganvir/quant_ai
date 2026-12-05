"""Clocked session-VWAP stretch on 1-minute bars.

One trade per symbol per session. After the open, the first stretch away from
session VWAP is bracketed either back to VWAP (fade) or further away
(continuation). Walk-forward may choose the direction and two round-number
risk settings, or stand aside. Nothing in this module is fit on the test month.

Costs are a fixed fraction of notional (India cash MIS taxes + slippage), so a
trade is profitable only if the price move clears that hurdle.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Literal

import numpy as np
import pandas as pd

from quant.research.explosive_research import transaction_cost

Direction = Literal["fade", "continue"]
Side = Literal["long", "short"]

# Locked structure. The grid below is the only search, and it is applied to
# training months only.
RANGE_CAP = 0.015
MIN_BARS = 250
MIN_REMAINING = 0.001
MORNING_END = 9 * 60 + 59
SIGNAL_START = 10 * 60 + 45
SIGNAL_END = 13 * 60
ENTRY_CUTOFF = 14 * 60
FLAT_MIN = 15 * 60 + 10
DEVS = (0.0030, 0.0045, 0.0060)
STOPS = (0.0025, 0.0040, 0.0055)
DIRECTIONS: tuple[Direction, ...] = ("fade", "continue")
TRAIN_MONTHS = 3
MIN_TRAIN_TRADES = 40

_COST_BUY = {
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
_COST_SELL = {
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


def round_trip_cost_frac(
    notional: float = 400_000.0,
    *,
    slip_bps: float = 3.0,
    flat_rs: float = 40.0,
) -> float:
    """Round-trip cost as a fraction of traded notional."""
    cost = transaction_cost(notional, "BUY", _COST_BUY)
    cost += transaction_cost(notional, "SELL", _COST_SELL)
    cost += flat_rs + notional * slip_bps / 10_000 * 2
    return cost / notional


@dataclass(frozen=True)
class StretchParams:
    direction: Direction
    dev: float
    stop: float

    def key(self) -> str:
        return f"{self.direction}|{self.dev:.4f}|{self.stop:.4f}"


def param_grid() -> list[StretchParams]:
    return [
        StretchParams(direction, dev, stop)
        for direction in DIRECTIONS
        for dev in DEVS
        for stop in STOPS
    ]


@dataclass(frozen=True)
class Session:
    symbol: str
    session_date: date
    month: str
    minute: np.ndarray
    open: np.ndarray
    high: np.ndarray
    low: np.ndarray
    close: np.ndarray
    vwap: np.ndarray


@dataclass(frozen=True)
class Trade:
    symbol: str
    session_date: date
    month: str
    direction: Direction
    dev: float
    stop: float
    side: Side
    gross: float
    reason: str
    entry_i: int
    entry: float
    frozen_vwap: float


def _month(d: date) -> str:
    return f"{d.year:04d}-{d.month:02d}"


def sessions_from_frame(df: pd.DataFrame) -> list[Session]:
    """Build regular-session arrays. Incomplete sessions are dropped."""
    if "symbol" not in df.columns:
        raise ValueError("frame must include a symbol column")
    out = df.copy()
    out["datetime"] = pd.to_datetime(out["datetime"], utc=True).dt.tz_convert("Asia/Kolkata")
    out = out.dropna(subset=["datetime", "open", "high", "low", "close"])
    out = out.sort_values(["symbol", "datetime"])
    out = out.drop_duplicates(["symbol", "datetime"], keep="last")
    out["session_date"] = out["datetime"].dt.date
    out["minute"] = out["datetime"].dt.hour * 60 + out["datetime"].dt.minute
    out = out[(out["minute"] >= 9 * 60 + 15) & (out["minute"] <= 15 * 60 + 29)]
    sessions: list[Session] = []
    for (sym, sd), g in out.groupby(["symbol", "session_date"], sort=True):
        if len(g) < MIN_BARS:
            continue
        minute = g["minute"].to_numpy(dtype=np.int16)
        high = g["high"].to_numpy(dtype=np.float64)
        low = g["low"].to_numpy(dtype=np.float64)
        close = g["close"].to_numpy(dtype=np.float64)
        vol = np.clip(g["volume"].to_numpy(dtype=np.float64), 0.0, None)
        typical = (high + low + close) / 3.0
        cum_vol = np.cumsum(vol)
        cum_pv = np.cumsum(typical * vol)
        count = np.arange(1, len(typical) + 1, dtype=np.float64)
        vwap = np.where(cum_vol > 0.0, cum_pv / cum_vol, np.cumsum(typical) / count)
        session_date = sd if isinstance(sd, date) else pd.Timestamp(sd).date()
        sessions.append(
            Session(
                str(sym),
                session_date,
                _month(session_date),
                minute,
                g["open"].to_numpy(dtype=np.float64),
                high,
                low,
                close,
                vwap,
            )
        )
    return sessions


def _side_for(stretched_up: bool, direction: Direction) -> Side:
    if direction == "fade":
        return "short" if stretched_up else "long"
    return "long" if stretched_up else "short"


def exit_bracket(
    session: Session,
    entry_i: int,
    entry: float,
    target: float,
    stop_px: float,
    side: Side,
) -> tuple[float, str]:
    """Path from the fill bar. Stop wins when stop and target print on the same bar."""
    minute = session.minute[entry_i:]
    high = session.high[entry_i:]
    low = session.low[entry_i:]
    close = session.close[entry_i:]
    if side == "long":
        stop_hits = np.flatnonzero(low <= stop_px)
        target_hits = np.flatnonzero(high >= target)
    else:
        stop_hits = np.flatnonzero(high >= stop_px)
        target_hits = np.flatnonzero(low <= target)
    flat_hits = np.flatnonzero(minute >= FLAT_MIN)
    stop_j = int(stop_hits[0]) if len(stop_hits) else 10**9
    target_j = int(target_hits[0]) if len(target_hits) else 10**9
    flat_j = int(flat_hits[0]) if len(flat_hits) else len(minute) - 1
    j = min(stop_j, target_j, flat_j)
    if j >= len(minute):
        j = len(minute) - 1
        reason = "eod"
        px = float(close[j])
    elif j == stop_j:
        reason = "stop"
        px = stop_px
    elif j == target_j:
        reason = "target"
        px = target
    else:
        reason = "time"
        px = float(close[j])
    if entry <= 0:
        return 0.0, reason
    if side == "long":
        return (px - entry) / entry, reason
    return (entry - px) / entry, reason


def run_session(session: Session, params: StretchParams) -> Trade | None:
    """First in-window VWAP stretch. Fill is the next bar's open. One trade max."""
    morning = session.minute <= MORNING_END
    if int(morning.sum()) < 30:
        return None
    first_open = float(session.open[0])
    if first_open <= 0:
        return None
    span = float(session.high[morning].max() - session.low[morning].min()) / first_open
    if span > RANGE_CAP:
        return None

    window = (session.minute >= SIGNAL_START) & (session.minute <= SIGNAL_END)
    idxs = np.flatnonzero(window)
    for i in idxs:
        vw = float(session.vwap[i])
        px = float(session.close[i])
        if vw <= 0 or px <= 0:
            continue
        signed = px / vw - 1.0
        if abs(signed) < params.dev:
            continue
        entry_i = int(i) + 1
        if entry_i >= len(session.minute):
            return None
        if int(session.minute[entry_i]) >= ENTRY_CUTOFF:
            return None
        entry = float(session.open[entry_i])
        if entry <= 0:
            return None
        # Stretch must still be open at the fill. Both directions need that.
        if signed > 0 and entry <= vw:
            return None
        if signed < 0 and entry >= vw:
            return None
        if abs(entry - vw) / entry < MIN_REMAINING:
            return None
        side = _side_for(signed > 0, params.direction)
        dist = abs(entry - vw)
        if side == "long":
            target = entry + dist
            stop_px = entry * (1.0 - params.stop)
        else:
            target = entry - dist
            stop_px = entry * (1.0 + params.stop)
        if side == "long" and stop_px >= entry:
            return None
        if side == "short" and stop_px <= entry:
            return None
        gross, reason = exit_bracket(session, entry_i, entry, target, stop_px, side)
        return Trade(
            session.symbol,
            session.session_date,
            session.month,
            params.direction,
            params.dev,
            params.stop,
            side,
            gross,
            reason,
            entry_i,
            entry,
            vw,
        )
    return None


def run_params(sessions: list[Session], params: StretchParams) -> list[Trade]:
    trades: list[Trade] = []
    for session in sessions:
        trade = run_session(session, params)
        if trade is not None:
            trades.append(trade)
    return trades


def _nets(trades: list[Trade], cost: float) -> np.ndarray:
    if not trades:
        return np.array([], dtype=np.float64)
    return np.array([t.gross - cost for t in trades], dtype=np.float64)


def profit_factor(nets: np.ndarray) -> float:
    wins = float(nets[nets > 0].sum()) if np.any(nets > 0) else 0.0
    losses = float(-nets[nets < 0].sum()) if np.any(nets < 0) else 0.0
    if losses <= 0:
        return float("inf") if wins > 0 else 0.0
    return wins / losses


def trade_stats(nets: np.ndarray) -> dict[str, float]:
    if len(nets) == 0:
        return {
            "n": 0,
            "total_bps": 0.0,
            "mean_bps": 0.0,
            "win_rate": 0.0,
            "profit_factor": 0.0,
        }
    return {
        "n": int(len(nets)),
        "total_bps": float(nets.sum() * 10_000),
        "mean_bps": float(nets.mean() * 10_000),
        "win_rate": float((nets > 0).mean()),
        "profit_factor": float(profit_factor(nets)),
    }


def select_params(
    by_param: dict[str, list[Trade]],
    grid: list[StretchParams],
    train_months: set[str],
    cost: float,
    min_trades: int,
    *,
    require_positive: bool = True,
) -> StretchParams | None:
    """Highest training mean net.

    With require_positive, return None when every eligible cell has mean <= 0
    so the book stands aside. Without it, return the least-bad cell anyway.
    """
    best: StretchParams | None = None
    best_mean = 0.0 if require_positive else float("-inf")
    best_pf = -1.0
    for params in grid:
        sample = [t for t in by_param[params.key()] if t.month in train_months]
        nets = _nets(sample, cost)
        if len(nets) < min_trades:
            continue
        mean = float(nets.mean())
        pf = profit_factor(nets)
        better = mean > best_mean or (mean == best_mean and pf > best_pf and (mean > 0 or not require_positive))
        if not better:
            continue
        if require_positive and mean <= 0:
            continue
        best = params
        best_mean = mean
        best_pf = pf
    return best


def _max_drawdown(daily: np.ndarray) -> float:
    """Most negative peak-to-trough of cumulative daily book return. <= 0."""
    if len(daily) == 0:
        return 0.0
    equity = np.cumsum(daily)
    peak = np.maximum.accumulate(equity)
    return float((equity - peak).min())


def _sharpe(daily: np.ndarray) -> float:
    if len(daily) < 2:
        return 0.0
    sd = float(daily.std(ddof=1))
    if sd <= 0:
        return 0.0
    return float(daily.mean() / sd * np.sqrt(252))


def _book_daily(
    sessions: list[Session],
    trades: list[Trade],
    months: set[str],
    n_symbols: int,
    cost: float,
) -> tuple[list[str], np.ndarray]:
    """Equal-weight book return on notional. Idle names contribute 0."""
    pnl: dict[date, float] = {}
    for trade in trades:
        if trade.month not in months:
            continue
        pnl[trade.session_date] = pnl.get(trade.session_date, 0.0) + (trade.gross - cost)
    days = sorted({s.session_date for s in sessions if s.month in months})
    labels = [d.isoformat() for d in days]
    if n_symbols <= 0:
        return labels, np.zeros(len(days))
    daily = np.array([pnl.get(d, 0.0) / n_symbols for d in days], dtype=np.float64)
    return labels, daily


@dataclass
class FoldResult:
    test_month: str
    train_months: list[str]
    params: StretchParams | None
    n: int
    total_bps: float
    mean_bps: float
    win_rate: float
    profit_factor: float
    median_config_mean_bps: float
    forced: StretchParams | None
    forced_n: int
    forced_mean_bps: float


@dataclass
class GridCell:
    params: StretchParams
    n: int
    gross_bps: float
    mean_bps: float
    total_bps: float
    win_rate: float
    profit_factor: float


@dataclass
class WalkForwardResult:
    folds: list[FoldResult]
    oos_trades: list[Trade]
    daily_labels: list[str]
    daily: np.ndarray
    frozen_params: StretchParams | None
    frozen_daily: np.ndarray
    frozen_trades: list[Trade]
    # Least-bad cell each fold, even when its training mean is negative.
    forced_trades: list[Trade]
    forced_daily: np.ndarray
    grid: list[GridCell]


def walk_forward(
    sessions: list[Session],
    cost: float,
    *,
    min_train_trades: int = MIN_TRAIN_TRADES,
    train_months_n: int = TRAIN_MONTHS,
) -> WalkForwardResult:
    grid = param_grid()
    by_param = {p.key(): run_params(sessions, p) for p in grid}
    months = sorted({s.month for s in sessions})
    symbols = {s.symbol for s in sessions}
    n_symbols = len(symbols)
    folds: list[FoldResult] = []
    oos: list[Trade] = []
    forced: list[Trade] = []
    oos_months: set[str] = set()

    for i in range(train_months_n, len(months)):
        train = months[i - train_months_n : i]
        test = months[i]
        train_set = set(train)
        chosen = select_params(by_param, grid, train_set, cost, min_train_trades)
        forced_params = select_params(
            by_param, grid, train_set, cost, min_train_trades, require_positive=False
        )
        config_means: list[float] = []
        for params in grid:
            sample = [t for t in by_param[params.key()] if t.month in train_set]
            nets = _nets(sample, cost)
            if len(nets) >= min_train_trades:
                config_means.append(float(nets.mean() * 10_000))
        median_bps = float(np.median(config_means)) if config_means else 0.0
        if chosen is None:
            stats = trade_stats(np.array([]))
        else:
            test_trades = [t for t in by_param[chosen.key()] if t.month == test]
            stats = trade_stats(_nets(test_trades, cost))
            oos.extend(test_trades)
        if forced_params is None:
            forced_sample: list[Trade] = []
        else:
            forced_sample = [t for t in by_param[forced_params.key()] if t.month == test]
            forced.extend(forced_sample)
        forced_stats = trade_stats(_nets(forced_sample, cost))
        oos_months.add(test)
        folds.append(
            FoldResult(
                test,
                list(train),
                chosen,
                int(stats["n"]),
                float(stats["total_bps"]),
                float(stats["mean_bps"]),
                float(stats["win_rate"]),
                float(stats["profit_factor"]),
                median_bps,
                forced_params,
                int(forced_stats["n"]),
                float(forced_stats["mean_bps"]),
            )
        )

    labels, daily = _book_daily(sessions, oos, oos_months, n_symbols, cost)
    frozen = select_params(by_param, grid, set(months[:train_months_n]), cost, min_train_trades)
    if frozen is None:
        frozen_trades: list[Trade] = []
    else:
        frozen_trades = [t for t in by_param[frozen.key()] if t.month in oos_months]
    _, frozen_daily = _book_daily(sessions, frozen_trades, oos_months, n_symbols, cost)
    _, forced_daily = _book_daily(sessions, forced, oos_months, n_symbols, cost)
    cells: list[GridCell] = []
    for params in grid:
        sample = [t for t in by_param[params.key()] if t.month in oos_months]
        nets = _nets(sample, cost)
        stats = trade_stats(nets)
        gross_bps = float(np.mean([t.gross for t in sample]) * 10_000) if sample else 0.0
        cells.append(
            GridCell(
                params,
                int(stats["n"]),
                gross_bps,
                float(stats["mean_bps"]),
                float(stats["total_bps"]),
                float(stats["win_rate"]),
                float(stats["profit_factor"]),
            )
        )
    return WalkForwardResult(
        folds,
        oos,
        labels,
        daily,
        frozen,
        frozen_daily,
        frozen_trades,
        forced,
        forced_daily,
        cells,
    )


def path_stats(daily: np.ndarray) -> dict[str, float]:
    if len(daily) == 0:
        return {"days": 0, "total_bps": 0.0, "sharpe": 0.0, "max_dd_bps": 0.0, "compounded": 0.0}
    equity = np.cumprod(1.0 + daily) - 1.0
    return {
        "days": int(len(daily)),
        "total_bps": float(daily.sum() * 10_000),
        "sharpe": _sharpe(daily),
        "max_dd_bps": float(_max_drawdown(daily) * 10_000),
        "compounded": float(equity[-1]),
    }


def monte_carlo_days(
    daily: np.ndarray,
    *,
    n_paths: int = 10_000,
    block: int = 5,
    seed: int = 7,
) -> dict[str, float]:
    """IID and block bootstrap of the out-of-sample daily book.

    Reports the share of paths that finish positive and the 5th percentile of
    total book return, in bps.
    """
    rng = np.random.default_rng(seed)
    n = len(daily)
    if n == 0:
        return {
            "iid_p_profit": 0.0,
            "iid_p05_bps": 0.0,
            "iid_p50_bps": 0.0,
            "block_p_profit": 0.0,
            "block_p05_bps": 0.0,
            "block_p50_bps": 0.0,
            "block_p95_dd_bps": 0.0,
        }

    def _totals(paths: np.ndarray) -> np.ndarray:
        return paths.sum(axis=1)

    iid = rng.choice(daily, size=(n_paths, n), replace=True)
    iid_total = _totals(iid)
    block = max(1, block)
    n_blocks = int(np.ceil(n / block))
    starts = rng.integers(0, n, size=(n_paths, n_blocks))
    blocked = np.empty((n_paths, n_blocks * block), dtype=np.float64)
    for b in range(n_blocks):
        idx = (starts[:, b : b + 1] + np.arange(block)) % n
        blocked[:, b * block : (b + 1) * block] = daily[idx]
    blocked = blocked[:, :n]
    block_total = _totals(blocked)
    # Drawdown on each block path (bps, negative).
    eq = np.cumsum(blocked, axis=1)
    peak = np.maximum.accumulate(eq, axis=1)
    dd = (eq - peak).min(axis=1)

    def _pack(total: np.ndarray) -> tuple[float, float, float]:
        return (
            float((total > 0).mean()),
            float(np.quantile(total, 0.05) * 10_000),
            float(np.quantile(total, 0.50) * 10_000),
        )

    iid_p, iid_p05, iid_p50 = _pack(iid_total)
    blk_p, blk_p05, blk_p50 = _pack(block_total)
    return {
        "iid_p_profit": iid_p,
        "iid_p05_bps": iid_p05,
        "iid_p50_bps": iid_p50,
        "block_p_profit": blk_p,
        "block_p05_bps": blk_p05,
        "block_p50_bps": blk_p50,
        "block_p95_dd_bps": float(np.quantile(dd, 0.05) * 10_000),
    }


def random_side_null(
    sessions: list[Session],
    oos_trades: list[Trade],
    cost: float,
    *,
    n_paths: int = 500,
    seed: int = 11,
) -> dict[str, float]:
    """Coin-flip the side at the same fills, with a symmetric target distance.

    p_value is the share of random-side paths whose mean net matches or beats
    the walk-forward trades. A high p-value means the chosen side is not special.
    """
    if not oos_trades:
        return {"p_value": 1.0, "actual_mean_bps": 0.0, "null_mean_bps": 0.0, "paths": 0}

    by_key = {(s.symbol, s.session_date): s for s in sessions}
    actual = _nets(oos_trades, cost)
    actual_mean = float(actual.mean())
    rng = np.random.default_rng(seed)
    path_means = np.empty(n_paths, dtype=np.float64)
    for p in range(n_paths):
        grosses = np.empty(len(oos_trades), dtype=np.float64)
        for k, trade in enumerate(oos_trades):
            session = by_key[(trade.symbol, trade.session_date)]
            side: Side = "long" if rng.random() < 0.5 else "short"
            dist = abs(trade.entry - trade.frozen_vwap)
            if side == "long":
                target = trade.entry + dist
                stop_px = trade.entry * (1.0 - trade.stop)
            else:
                target = trade.entry - dist
                stop_px = trade.entry * (1.0 + trade.stop)
            gross, _ = exit_bracket(session, trade.entry_i, trade.entry, target, stop_px, side)
            grosses[k] = gross
        path_means[p] = float((grosses - cost).mean())
    return {
        "p_value": float((path_means >= actual_mean).mean()),
        "actual_mean_bps": actual_mean * 10_000,
        "null_mean_bps": float(path_means.mean() * 10_000),
        "paths": int(n_paths),
    }
