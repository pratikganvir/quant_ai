"""Read locally cached Upstox NSE option OHLCV (no API)."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterable

import pandas as pd
import pyarrow.parquet as pq

from quant.config import UPSTOX_CACHE_DIR
from quant.data.upstox import CandleInterval, _is_intraday_interval
from quant.data.upstox_options import (
    OptionContract,
    filter_contracts,
    option_cache_symbol,
    option_history_path,
    option_symbols_dir,
    read_all_option_contracts,
)

OPTION_INTERVAL_DAY = "day"


@dataclass(frozen=True)
class OptionCoverage:
    symbol: str
    trading_symbol: str | None
    underlying: str | None
    expiry: str | None
    strike: float | None
    option_type: str | None
    weekly: bool | None
    expired: bool | None
    first_date: str | None
    last_date: str | None
    n_bars: int
    cache_path: str
    interval: str


def list_cached_option_symbols(
    cache_dir: Path | None = None,
    *,
    interval: CandleInterval = OPTION_INTERVAL_DAY,
) -> list[str]:
    d = option_symbols_dir(cache_dir or UPSTOX_CACHE_DIR, interval=interval)
    if not d.is_dir():
        return []
    return sorted(p.stem.upper() for p in d.glob("*.parquet"))


def _coverage_from_parquet(
    cache_symbol: str,
    path: Path,
    *,
    interval: CandleInterval,
    contract: OptionContract | None,
) -> OptionCoverage:
    first = last = None
    n_bars = 0
    try:
        col = "datetime" if _is_intraday_interval(interval) else "date"
        table = pq.read_table(path, columns=[col] if _parquet_has_column(path, col) else None)
        n_bars = int(table.num_rows)
        if n_bars:
            series = pd.to_datetime(table.column(col).to_pandas(), errors="coerce").dropna()
            if not series.empty:
                first = _fmt_bound(series.min(), interval)
                last = _fmt_bound(series.max(), interval)
    except Exception:
        n_bars = 0
    return OptionCoverage(
        symbol=cache_symbol,
        trading_symbol=contract.trading_symbol if contract else None,
        underlying=contract.underlying if contract else None,
        expiry=contract.expiry.isoformat() if contract else None,
        strike=contract.strike if contract else None,
        option_type=contract.option_type if contract else None,
        weekly=contract.weekly if contract else None,
        expired=contract.expired if contract else None,
        first_date=first,
        last_date=last,
        n_bars=n_bars,
        cache_path=str(path),
        interval=interval,
    )


def _parquet_has_column(path: Path, col: str) -> bool:
    try:
        schema = pq.read_schema(path)
        return col in schema.names
    except Exception:
        return False


def _fmt_bound(value: Any, interval: CandleInterval) -> str:
    ts = pd.Timestamp(value)
    if interval in ("1minute", "30minute"):
        return ts.isoformat()
    return ts.date().isoformat()


def list_option_coverage(
    *,
    cache_dir: Path | None = None,
    interval: CandleInterval = OPTION_INTERVAL_DAY,
    underlying: str | None = None,
    expiry: str | date | None = None,
    option_type: str | None = None,
    strike: float | None = None,
    strike_min: float | None = None,
    strike_max: float | None = None,
    weekly: bool | None = None,
    prefix: str | None = None,
    symbols: Iterable[str] | None = None,
    cached_only: bool = True,
) -> list[OptionCoverage]:
    """Inventory per-contract option parquets, joined with the instrument map when present."""
    root = cache_dir or UPSTOX_CACHE_DIR
    contracts = read_all_option_contracts(root)
    expiry_d: date | None = None
    if expiry is not None:
        expiry_d = (
            expiry
            if isinstance(expiry, date) and not isinstance(expiry, datetime)
            else date.fromisoformat(str(expiry)[:10])
        )

    wanted_syms = [option_cache_symbol(s) for s in symbols] if symbols else None
    filtered = any(
        v is not None
        for v in (underlying, expiry_d, option_type, strike, strike_min, strike_max, weekly, prefix, wanted_syms)
    )
    if filtered:
        matched = filter_contracts(
            contracts,
            underlying=underlying,
            expiry=expiry_d,
            option_type=option_type,
            strike=strike,
            strike_min=strike_min,
            strike_max=strike_max,
            weekly=weekly,
            prefix=prefix,
            symbols=wanted_syms,
        )
        matched_ids = {c.cache_symbol for c in matched}
        by_id = {c.cache_symbol: c for c in matched}
    else:
        matched = list(contracts.values())
        matched_ids = None
        by_id = contracts

    parquet_syms = wanted_syms if wanted_syms is not None else list_cached_option_symbols(root, interval=interval)

    out: list[OptionCoverage] = []
    for cache_sym in parquet_syms:
        if matched_ids is not None and cache_sym not in matched_ids:
            continue
        path = option_history_path(root, cache_sym, interval=interval)
        if not path.is_file():
            continue
        out.append(
            _coverage_from_parquet(
                cache_sym,
                path,
                interval=interval,
                contract=by_id.get(cache_sym) or contracts.get(cache_sym),
            )
        )

    if not cached_only:
        have = {r.symbol for r in out}
        pool = matched if filtered else list(contracts.values())
        for c in pool:
            if c.cache_symbol in have:
                continue
            path = option_history_path(root, c.cache_symbol, interval=interval)
            out.append(
                OptionCoverage(
                    symbol=c.cache_symbol,
                    trading_symbol=c.trading_symbol,
                    underlying=c.underlying,
                    expiry=c.expiry.isoformat(),
                    strike=c.strike,
                    option_type=c.option_type,
                    weekly=c.weekly,
                    expired=c.expired,
                    first_date=None,
                    last_date=None,
                    n_bars=0,
                    cache_path=str(path),
                    interval=interval,
                )
            )
    return sorted(out, key=lambda r: (r.underlying or "", r.expiry or "", r.strike or 0.0, r.symbol))


def coverage_as_dicts(rows: list[OptionCoverage]) -> list[dict[str, Any]]:
    return [asdict(r) for r in rows]


def list_option_underlyings(
    *,
    cache_dir: Path | None = None,
    interval: CandleInterval = OPTION_INTERVAL_DAY,
) -> list[dict[str, Any]]:
    root = cache_dir or UPSTOX_CACHE_DIR
    contracts = read_all_option_contracts(root)
    cached = set(list_cached_option_symbols(root, interval=interval))
    mapped = {c.cache_symbol for c in contracts.values()}
    counts: dict[str, dict[str, Any]] = {}
    for c in contracts.values():
        slot = counts.setdefault(
            c.underlying,
            {"underlying": c.underlying, "n_contracts": 0, "n_cached": 0},
        )
        slot["n_contracts"] += 1
        if c.cache_symbol in cached:
            slot["n_cached"] += 1
    unknown = [s for s in cached if s not in mapped]
    if unknown:
        slot = counts.setdefault(
            "UNKNOWN",
            {"underlying": "UNKNOWN", "n_contracts": 0, "n_cached": 0},
        )
        slot["n_contracts"] += len(unknown)
        slot["n_cached"] += len(unknown)
    return sorted(counts.values(), key=lambda r: r["underlying"])


def resolve_cached_option_symbol(symbol: str, *, cache_dir: Path | None = None) -> str:
    raw = symbol.strip()
    cache_sym = option_cache_symbol(raw)
    root = cache_dir or UPSTOX_CACHE_DIR
    contracts = read_all_option_contracts(root)
    if cache_sym in contracts:
        return cache_sym
    upper = raw.upper()
    for c in contracts.values():
        if c.trading_symbol.upper() == upper or c.cache_symbol == upper:
            return c.cache_symbol
    return cache_sym


def get_option_bars(
    symbol: str,
    *,
    date_start: str | date | datetime | None = None,
    date_end: str | date | datetime | None = None,
    limit: int | None = None,
    interval: CandleInterval = OPTION_INTERVAL_DAY,
    cache_dir: Path | None = None,
) -> tuple[list[dict[str, Any]], OptionContract | None]:
    """Option OHLCV rows for one contract from on-disk Upstox cache."""
    root = cache_dir or UPSTOX_CACHE_DIR
    cache_sym = resolve_cached_option_symbol(symbol, cache_dir=root)
    path = option_history_path(root, cache_sym, interval=interval)
    if not path.is_file():
        raise FileNotFoundError(f"No option cache for {cache_sym} at {path}")

    df = pd.read_parquet(path)
    contract = read_all_option_contracts(root).get(cache_sym)
    if df.empty:
        return [], contract

    intraday = _is_intraday_interval(interval) and "datetime" in df.columns
    if intraday:
        df["datetime"] = pd.to_datetime(df["datetime"], errors="coerce")
        df = df.dropna(subset=["datetime"])
        start = pd.Timestamp(date_start) if date_start is not None else None
        end = pd.Timestamp(date_end) if date_end is not None else None
        if start is not None:
            df = df.loc[df["datetime"] >= start]
        if end is not None:
            if end.time() == datetime.min.time():
                df = df.loc[df["datetime"].dt.date <= end.date()]
            else:
                df = df.loc[df["datetime"] <= end]
        df = df.sort_values("datetime")
    else:
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        df = df.dropna(subset=["date"])
        if date_start is not None:
            start_d = pd.Timestamp(date_start).date()
            df = df.loc[df["date"].dt.date >= start_d]
        if date_end is not None:
            end_d = pd.Timestamp(date_end).date()
            df = df.loc[df["date"].dt.date <= end_d]
        df = df.sort_values("date")

    if limit is not None and limit > 0:
        df = df.tail(int(limit))

    rows: list[dict[str, Any]] = []
    for _, r in df.iterrows():
        oi_val = r["oi"] if "oi" in df.columns else None
        try:
            oi = None if oi_val is None or (isinstance(oi_val, float) and pd.isna(oi_val)) else float(oi_val)
        except (TypeError, ValueError):
            oi = None
        bar: dict[str, Any] = {
            "symbol": cache_sym,
            "open": float(r["open"]),
            "high": float(r["high"]),
            "low": float(r["low"]),
            "close": float(r["close"]),
            "volume": float(r["volume"]),
            "oi": oi,
        }
        if intraday:
            bar["datetime"] = r["datetime"].isoformat()
            bar["date"] = r["datetime"].date().isoformat()
        else:
            bar["date"] = r["date"].date().isoformat()
        rows.append(bar)
    return rows, contract
