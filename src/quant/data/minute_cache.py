"""Read locally cached Upstox 1-minute OHLCV (no API)."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterable

import pandas as pd
import pyarrow.parquet as pq

from quant.config import UPSTOX_CACHE_DIR
from quant.data.upstox import list_cached_symbols, symbol_history_path

MINUTE_INTERVAL = "1minute"


@dataclass(frozen=True)
class StockMinuteCoverage:
    symbol: str
    first_datetime: str | None
    last_datetime: str | None
    n_bars: int
    cache_path: str


def minute_symbols_dir(cache_dir: Path | None = None) -> Path:
    root = cache_dir or UPSTOX_CACHE_DIR
    return root / "symbols" / f"nse_{MINUTE_INTERVAL}"


def list_minute_stock_coverage(
    *,
    cache_dir: Path | None = None,
    symbols: Iterable[str] | None = None,
) -> list[StockMinuteCoverage]:
    """Inventory per-symbol 1-minute parquets (datetime range + row count)."""
    root = cache_dir or UPSTOX_CACHE_DIR
    syms = [s.upper() for s in symbols] if symbols else list_cached_symbols(root, interval=MINUTE_INTERVAL)
    out: list[StockMinuteCoverage] = []
    for sym in syms:
        path = symbol_history_path(root, sym, interval=MINUTE_INTERVAL)
        if not path.is_file():
            continue
        try:
            table = pq.read_table(path, columns=["datetime"])
            if table.num_rows == 0:
                out.append(StockMinuteCoverage(sym, None, None, 0, str(path)))
                continue
            ts = pd.to_datetime(table.column("datetime").to_pandas(), errors="coerce").dropna()
            if ts.empty:
                out.append(StockMinuteCoverage(sym, None, None, 0, str(path)))
                continue
            out.append(
                StockMinuteCoverage(
                    sym,
                    ts.min().isoformat(),
                    ts.max().isoformat(),
                    int(table.num_rows),
                    str(path),
                )
            )
        except Exception:
            out.append(StockMinuteCoverage(sym, None, None, 0, str(path)))
    return sorted(out, key=lambda r: r.symbol)


def coverage_as_dicts(rows: list[StockMinuteCoverage]) -> list[dict[str, Any]]:
    return [asdict(r) for r in rows]


def _parse_bound(raw: str | date | datetime | None) -> pd.Timestamp | None:
    if raw is None:
        return None
    return pd.Timestamp(raw)


def get_minute_bars(
    symbol: str,
    *,
    date_start: str | date | datetime | None = None,
    date_end: str | date | datetime | None = None,
    limit: int | None = None,
    cache_dir: Path | None = None,
) -> list[dict[str, Any]]:
    """1-minute OHLCV rows for one symbol from on-disk Upstox cache."""
    sym = symbol.strip().upper()
    path = symbol_history_path(cache_dir or UPSTOX_CACHE_DIR, sym, interval=MINUTE_INTERVAL)
    if not path.is_file():
        raise FileNotFoundError(f"No 1-minute cache for {sym} at {path}")

    df = pd.read_parquet(path)
    if df.empty:
        return []

    df["datetime"] = pd.to_datetime(df["datetime"], errors="coerce")
    df = df.dropna(subset=["datetime"])

    start = _parse_bound(date_start)
    if start is not None:
        df = df.loc[df["datetime"] >= start]
    end = _parse_bound(date_end)
    if end is not None:
        if end.time() == datetime.min.time():
            df = df.loc[df["datetime"].dt.date <= end.date()]
        else:
            df = df.loc[df["datetime"] <= end]

    df = df.sort_values("datetime")
    if limit is not None and limit > 0:
        df = df.tail(int(limit))

    rows: list[dict[str, Any]] = []
    for _, r in df.iterrows():
        rows.append(
            {
                "datetime": r["datetime"].isoformat(),
                "date": r["datetime"].date().isoformat(),
                "symbol": sym,
                "open": float(r["open"]),
                "high": float(r["high"]),
                "low": float(r["low"]),
                "close": float(r["close"]),
                "volume": float(r["volume"]),
            }
        )
    return rows