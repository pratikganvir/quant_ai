"""Fetch Upstox history into the local cache when a requested window is missing.

Equity symbols land in the same parquet layout the daily, weekly, monthly, and
1-minute readers already use. Index names (NIFTY, BANKNIFTY, …) and raw Upstox
instrument keys are stored beside them. Option contracts use the F&O cache.
"""

from __future__ import annotations

import re
import threading
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import pandas as pd

from quant.data.upstox import (
    UpstoxClient,
    UpstoxError,
    parse_candle_period,
    symbol_api_chunks,
    symbol_history_path,
    _is_intraday_interval,
)
from quant.data.upstox_options import (
    INDEX_UNDERLYING_KEYS,
    filter_contracts,
    load_nse_fo_opt_map,
    option_cache_symbol,
    option_history_path,
    read_all_option_contracts,
    sync_option_contract,
)

_SYNC_LOCK = threading.Lock()
_OPTION_TAIL = re.compile(r"\d+(?:\.\d+)?(?:CE|PE)$")
_UNSAFE = re.compile(r"[^A-Z0-9._-]+")

def normalize_period(period: str | None, *, api_version: str = "auto") -> str:
    return parse_candle_period(period, api_version=api_version).key


def request_span_cap(period: str, *, api_version: str = "auto") -> int:
    """Safety cap for one MCP sync, wider than a single Upstox HTTP window."""
    spec = parse_candle_period(period, api_version=api_version)
    if spec.same_calendar_month:
        return 120
    if spec.intraday:
        return 400
    if spec.key == "day":
        return 365 * 20
    return 365 * 40

_PUBLIC_KEYS = (
    "symbol",
    "instrument",
    "instrument_key",
    "period",
    "interval",
    "start",
    "end",
    "status",
    "rows",
    "api_calls",
    "error",
    "trading_symbol",
    "underlying",
    "expiry",
    "strike",
    "option_type",
    "api_version",
    "partial",
    "pending_from",
    "pending_to",
)


def looks_like_option(symbol: str) -> bool:
    text = symbol.strip().upper()
    return bool(_OPTION_TAIL.search(text))


def sync_public(result: dict[str, Any] | None) -> dict[str, Any] | None:
    """Drop parquet paths and candle rows from a sync result."""
    if not result:
        return None
    out: dict[str, Any] = {}
    for key in _PUBLIC_KEYS:
        value = result.get(key)
        if value is not None:
            out[key] = value
    nested = result.get("sync")
    if isinstance(nested, dict):
        out["sync"] = nested
    return out


def index_history_path(cache_root: Path, symbol: str, *, interval: str) -> Path:
    sub = "nse_index" if interval == "day" else f"nse_index_{interval}"
    return cache_root / "symbols" / sub / f"{symbol.strip().upper()}.parquet"


def instrument_history_path(cache_root: Path, instrument_key: str, *, interval: str) -> Path:
    safe = _UNSAFE.sub("_", instrument_key.strip().upper()).strip("_") or "UNKNOWN"
    sub = "instrument" if interval == "day" else f"instrument_{interval}"
    return cache_root / "symbols" / sub / f"{safe}.parquet"


def read_ohlcv_bars(
    path: Path,
    symbol: str,
    *,
    interval: str,
    date_start: str | date | None = None,
    date_end: str | date | None = None,
    limit: int | None = None,
) -> list[dict[str, Any]]:
    """Read one cached parquet and filter to the requested window."""
    if not path.is_file():
        return []
    df = pd.read_parquet(path)
    if df.empty:
        return []

    intraday = _is_intraday_interval(interval) and "datetime" in df.columns
    if intraday:
        df["datetime"] = pd.to_datetime(df["datetime"], errors="coerce")
        df = df.dropna(subset=["datetime"])
        if date_start is not None and str(date_start).strip():
            df = df.loc[df["datetime"] >= pd.Timestamp(date_start)]
        if date_end is not None and str(date_end).strip():
            end = pd.Timestamp(date_end)
            if end.time() == datetime.min.time():
                df = df.loc[df["datetime"].dt.date <= end.date()]
            else:
                df = df.loc[df["datetime"] <= end]
        df = df.sort_values("datetime")
    elif "date" in df.columns:
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        df = df.dropna(subset=["date"])
        if date_start is not None and str(date_start).strip():
            start = pd.Timestamp(date_start).date()
            df = df.loc[df["date"].dt.date >= start]
        if date_end is not None and str(date_end).strip():
            end_d = pd.Timestamp(date_end).date()
            df = df.loc[df["date"].dt.date <= end_d]
        df = df.sort_values("date")

    if limit is not None and limit > 0:
        df = df.tail(int(limit))

    rows: list[dict[str, Any]] = []
    for _, record in df.iterrows():
        bar: dict[str, Any] = {
            "symbol": symbol,
            "open": float(record["open"]),
            "high": float(record["high"]),
            "low": float(record["low"]),
            "close": float(record["close"]),
            "volume": float(record["volume"]),
        }
        if "oi" in df.columns and pd.notna(record["oi"]):
            bar["oi"] = float(record["oi"])
        if intraday:
            bar["datetime"] = record["datetime"].isoformat()
            bar["date"] = record["datetime"].date().isoformat()
        elif "date" in record and pd.notna(record["date"]):
            bar["date"] = pd.Timestamp(record["date"]).date().isoformat()
        rows.append(bar)
    return rows


def _as_date(raw: str | date | datetime | None) -> date | None:
    if raw is None:
        return None
    if isinstance(raw, datetime):
        return raw.date()
    if isinstance(raw, date):
        return raw
    text = str(raw).strip()
    if not text:
        return None
    return date.fromisoformat(text[:10])


def resolve_window(
    interval: str,
    date_start: str | date | None,
    date_end: str | date | None,
    *,
    today: date | None = None,
    api_version: str = "auto",
) -> tuple[date, date]:
    """Default a missing bound. An explicit range is kept even when it is only partly cached."""
    spec = parse_candle_period(interval, api_version=api_version)
    end = _as_date(date_end) or (today or date.today())
    start = _as_date(date_start)
    if start is None:
        if spec.same_calendar_month:
            start = end - timedelta(days=29)
        elif spec.key == "day":
            start = end - timedelta(days=365)
        elif spec.intraday:
            start = end - timedelta(days=89)
        else:
            start = end - timedelta(days=365 * 10)
    if start > end:
        raise ValueError(f"date_start {start.isoformat()} is after date_end {end.isoformat()}")
    return start, end


def _base(
    *,
    symbol: str,
    instrument: str,
    period: str,
    start: date,
    end: date,
    instrument_key: str | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "symbol": symbol,
        "instrument": instrument,
        "period": period,
        "interval": period,
        "start": start.isoformat(),
        "end": end.isoformat(),
    }
    if instrument_key:
        payload["instrument_key"] = instrument_key
    return payload


def _with_bars(
    result: dict[str, Any],
    *,
    interval: str,
    date_start: str | date | None,
    date_end: str | date | None,
    limit: int | None,
    include_bars: bool,
) -> dict[str, Any]:
    if not include_bars:
        return result
    path = result.get("path")
    bars = (
        read_ohlcv_bars(
            Path(path),
            str(result.get("symbol") or ""),
            interval=interval,
            date_start=date_start,
            date_end=date_end,
            limit=limit,
        )
        if path
        else []
    )
    result = dict(result)
    result["bars"] = bars
    result["count"] = len(bars)
    return result


def _sync_equity_like(
    client: UpstoxClient,
    *,
    symbol: str,
    instrument: str,
    instrument_key: str | None,
    history_path: Path | None,
    start: date,
    end: date,
    interval: str,
    refresh: bool,
    api_version: str = "auto",
    max_missing_days: int | None = None,
) -> dict[str, Any]:
    base = _base(
        symbol=symbol,
        instrument=instrument,
        period=interval,
        start=start,
        end=end,
        instrument_key=instrument_key,
    )
    base["api_version"] = api_version
    try:
        synced = client.sync_symbol(
            symbol,
            start,
            end,
            interval=interval,
            refresh_cache=refresh,
            instrument_key=instrument_key,
            history_path=history_path,
            api_version=api_version,
            max_missing_days=max_missing_days,
        )
    except UpstoxError as exc:
        return {**base, "status": "error", "error": str(exc), "rows": 0, "api_calls": 0}
    except Exception as exc:
        return {**base, "status": "error", "error": str(exc), "rows": 0, "api_calls": 0}
    return {**base, **synced, "instrument": instrument}


def _resolve_option(client: UpstoxClient, symbol: str) -> list[Any]:
    disk = filter_contracts(read_all_option_contracts(client.cache_dir), symbols=[symbol])
    if disk:
        return disk
    return filter_contracts(load_nse_fo_opt_map(client), symbols=[symbol])


def _option_cache_hit(
    client: UpstoxClient,
    symbol: str,
    start: date,
    end: date,
    interval: str,
    *,
    api_version: str,
) -> dict[str, Any] | None:
    """Return a cached summary when the option parquet already covers the window."""
    spec = parse_candle_period(interval, api_version=api_version)
    cache_dir = getattr(client, "cache_dir", None)
    if cache_dir is None:
        return None
    path = option_history_path(cache_dir, option_cache_symbol(symbol), interval=spec.key)
    if not path.is_file():
        return None
    existing = pd.read_parquet(path)
    if existing.empty or "date" not in existing.columns:
        return None
    existing = existing.copy()
    existing["date"] = pd.to_datetime(existing["date"]).dt.date
    if symbol_api_chunks(existing, start, end, interval=spec.key, spec=spec):
        return None
    return {
        "status": "cached",
        "rows": len(existing),
        "api_calls": 0,
        "path": str(path),
        "interval": spec.key,
        "api_version": spec.api_version,
    }


def _sync_option(
    client: UpstoxClient,
    symbol: str,
    start: date,
    end: date,
    interval: str,
    refresh: bool,
    api_version: str = "auto",
    max_missing_days: int | None = None,
) -> dict[str, Any]:
    base = _base(symbol=symbol.strip().upper(), instrument="option", period=interval, start=start, end=end)
    base["api_version"] = api_version
    if not refresh:
        cached = _option_cache_hit(
            client, symbol, start, end, interval, api_version=api_version
        )
        if cached is not None:
            return {**base, **cached, "instrument": "option"}
    try:
        matches = _resolve_option(client, symbol)
    except (UpstoxError, ValueError) as exc:
        return {**base, "status": "error", "error": str(exc), "rows": 0, "api_calls": 0}
    if len(matches) != 1:
        return {
            **base,
            "status": "unknown_symbol",
            "error": f"No unique option contract for {symbol.strip().upper()} ({len(matches)} matches).",
            "rows": 0,
            "api_calls": 0,
        }
    contract = matches[0]
    try:
        synced = sync_option_contract(
            client,
            contract,
            start,
            end,
            interval=interval,
            refresh_cache=refresh,
            api_version=api_version,
            max_missing_days=max_missing_days,
        )
    except UpstoxError as exc:
        return {**base, "status": "error", "error": str(exc), "rows": 0, "api_calls": 0}
    except Exception as exc:
        return {**base, "status": "error", "error": str(exc), "rows": 0, "api_calls": 0}
    return {**base, **synced, "instrument": "option"}


def ensure_market_data(
    *,
    symbol: str | None = None,
    instrument_key: str | None = None,
    instrument: str = "auto",
    period: str = "day",
    date_start: str | date | None = None,
    date_end: str | date | None = None,
    refresh: bool = False,
    include_bars: bool = False,
    limit: int | None = None,
    client: UpstoxClient | None = None,
    today: date | None = None,
    api_version: str = "auto",
) -> dict[str, Any]:
    """Sync one instrument for ``period`` when the local cache does not already cover it.

    ``instrument`` is ``auto``, ``equity``, ``option``, ``index``, or ``instrument``.
    ``auto`` treats ``NSE_*|...`` keys as raw instruments, ``*CE``/``*PE`` symbols as
    options, known index names as indices, and everything else as NSE equity.
    Fully cached windows return ``status=cached`` and do not call the candle API.
    """
    label = (symbol or "").strip()
    key = (instrument_key or "").strip() or None
    kind = (instrument or "auto").strip().lower()
    if kind in ("stock", "eq"):
        kind = "equity"
    if kind in ("key", "instrument_key"):
        kind = "instrument"
    if kind not in ("auto", "equity", "option", "index", "instrument"):
        return {
            "status": "bad_request",
            "error": "instrument must be auto, equity, option, index, or instrument",
            "symbol": label.upper(),
        }

    try:
        interval = normalize_period(period, api_version=api_version)
        start, end = resolve_window(
            interval, date_start, date_end, today=today, api_version=api_version
        )
    except ValueError as exc:
        return {"status": "bad_request", "error": str(exc), "symbol": label.upper(), "period": period}

    if key and kind in ("auto", "instrument"):
        kind = "instrument"
    elif kind == "auto":
        if looks_like_option(label):
            kind = "option"
        elif label.upper() in INDEX_UNDERLYING_KEYS:
            kind = "index"
        else:
            kind = "equity"

    if kind == "instrument" and not key:
        return {
            "status": "bad_request",
            "error": "instrument_key is required when instrument is 'instrument'",
            "symbol": label.upper(),
            "period": interval,
        }
    if kind != "instrument" and not label:
        return {
            "status": "bad_request",
            "error": "symbol is required",
            "period": interval,
        }

    owner = client or UpstoxClient()
    budget = request_span_cap(interval, api_version=api_version)
    with _SYNC_LOCK:
        if kind == "option":
            result = _sync_option(
                owner, label, start, end, interval, refresh, api_version, budget
            )
        elif kind == "index":
            sym = label.upper()
            resolved = INDEX_UNDERLYING_KEYS.get(sym)
            if not resolved:
                result = {
                    **_base(symbol=sym, instrument="index", period=interval, start=start, end=end),
                    "status": "unknown_symbol",
                    "error": f"Unknown index {sym}. Known: {', '.join(sorted(INDEX_UNDERLYING_KEYS))}.",
                    "rows": 0,
                    "api_calls": 0,
                }
            else:
                result = _sync_equity_like(
                    owner,
                    symbol=sym,
                    instrument="index",
                    instrument_key=resolved,
                    history_path=index_history_path(owner.cache_dir, sym, interval=interval),
                    start=start,
                    end=end,
                    interval=interval,
                    refresh=refresh,
                    api_version=api_version,
                    max_missing_days=budget,
                )
        elif kind == "instrument":
            assert key is not None
            sym = label.upper() or _UNSAFE.sub("_", key.upper()).strip("_")
            result = _sync_equity_like(
                owner,
                symbol=sym,
                instrument="instrument",
                instrument_key=key,
                history_path=instrument_history_path(owner.cache_dir, key, interval=interval),
                start=start,
                end=end,
                interval=interval,
                refresh=refresh,
                api_version=api_version,
                max_missing_days=budget,
            )
        else:
            result = _sync_equity_like(
                owner,
                symbol=label.upper(),
                instrument="equity",
                instrument_key=None,
                history_path=None,
                start=start,
                end=end,
                interval=interval,
                refresh=refresh,
                api_version=api_version,
                max_missing_days=budget,
            )
        return _with_bars(
            result,
            interval=interval,
            date_start=date_start or start,
            date_end=date_end or end,
            limit=limit,
            include_bars=include_bars,
        )


def cache_covers_request(path: Path, date_start: str | date | None, date_end: str | date | None) -> bool:
    """True when a file exists and the caller did not ask for an explicit window."""
    return path.is_file() and _as_date(date_start) is None and _as_date(date_end) is None


def ensure_fundamentals(
    symbol: str,
    resource: str = "profile",
    *,
    refresh: bool = False,
) -> dict[str, Any]:
    """Fetch one fundamentals resource when the gzip cache file is missing."""
    from quant.data.upstox_fundamentals import FUNDAMENTAL_RESOURCES, sync_fundamentals

    sym = symbol.strip().upper()
    res = resource.strip().lower()
    if res not in FUNDAMENTAL_RESOURCES:
        return {
            "status": "bad_request",
            "error": f"Unknown resource {resource!r}. Choose from {', '.join(FUNDAMENTAL_RESOURCES)}.",
            "symbol": sym,
            "resource": res,
        }
    with _SYNC_LOCK:
        try:
            summary = sync_fundamentals(
                [sym],
                resources=[res],
                refresh_cache=refresh,
                show_progress=False,
            )
        except Exception as exc:
            return {"status": "error", "error": str(exc), "symbol": sym, "resource": res, "instrument": "equity"}
    if summary.get("symbols_skipped_no_isin"):
        status = "unknown_symbol"
    elif summary.get("fetches_error") and not summary.get("fetches_ok") and not summary.get("cache_hits_skipped"):
        status = "error"
    elif summary.get("fetches_ok"):
        status = "updated"
    else:
        status = "cached"
    return {
        "status": status,
        "symbol": sym,
        "resource": res,
        "instrument": "equity",
        "sync": summary,
    }
