"""Upstox NSE F&O option contracts → local parquet cache.

Live contracts come from the NSE instruments dump (same file as EQ).
Expired contracts and their candles use Upstox Plus ``/v2/expired-instruments/*``.
"""

from __future__ import annotations

import gzip
import json
import re
import sys
import time
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence
from urllib.parse import quote

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from quant.config import UPSTOX_CACHE_DIR
from quant.data.upstox import (
    NSE_INSTRUMENTS_URL,
    UPSTOX_BASE_URL,
    CandleInterval,
    CandleSpec,
    UpstoxClient,
    UpstoxError,
    candle_api_cache_path,
    historical_candle_url,
    _normalize_bar_datetimes,
    parse_candle_period,
    read_json_cache,
    windows_to_fetch,
    write_json_cache,
    _pending_fields,
    _is_intraday_interval,
)

IST = timezone(timedelta(hours=5, minutes=30))
OPTION_TYPES = frozenset({"CE", "PE"})
OPTION_DAY_SUBDIR = "nse_fo_opt"
_UNSAFE_CACHE_NAME = re.compile(r"[^A-Z0-9._-]+")

# Fallback when the FO dump has no row for this underlying yet.
INDEX_UNDERLYING_KEYS: dict[str, str] = {
    "NIFTY": "NSE_INDEX|Nifty 50",
    "BANKNIFTY": "NSE_INDEX|Nifty Bank",
    "FINNIFTY": "NSE_INDEX|Nifty Fin Service",
    "MIDCPNIFTY": "NSE_INDEX|NIFTY MID SELECT",
    "NIFTYNXT50": "NSE_INDEX|NIFTY NEXT 50",
}


@dataclass(frozen=True)
class OptionContract:
    trading_symbol: str
    cache_symbol: str
    instrument_key: str
    underlying: str
    underlying_key: str
    expiry: date
    strike: float
    option_type: str
    lot_size: int | None
    weekly: bool
    expired: bool
    segment: str = "NSE_FO"

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["expiry"] = self.expiry.isoformat()
        return d


def option_cache_symbol(trading_symbol: str) -> str:
    """Filesystem-safe id for parquet names (expired symbols have spaces)."""
    s = trading_symbol.strip().upper()
    s = _UNSAFE_CACHE_NAME.sub("_", s).strip("_")
    return s or "UNKNOWN"


def option_instruments_map_path(cache_root: Path) -> Path:
    return cache_root / "instruments" / "nse_fo_opt_map.json.gz"


def expired_opt_contracts_path(cache_root: Path, underlying: str, expiry: date) -> Path:
    return (
        cache_root
        / "instruments"
        / "nse_fo_opt_expired"
        / f"{option_cache_symbol(underlying)}_{expiry.isoformat()}.json.gz"
    )


def expired_expiries_path(cache_root: Path, underlying_key: str) -> Path:
    safe = option_cache_symbol(underlying_key.replace("|", "_"))
    return cache_root / "instruments" / "nse_fo_opt_expiries" / f"{safe}.json.gz"


def option_history_path(
    cache_root: Path,
    cache_symbol: str,
    *,
    interval: CandleInterval = "day",
) -> Path:
    sub = OPTION_DAY_SUBDIR if interval == "day" else f"{OPTION_DAY_SUBDIR}_{interval}"
    return cache_root / "symbols" / sub / f"{option_cache_symbol(cache_symbol)}.parquet"


def option_symbols_dir(cache_root: Path | None = None, *, interval: CandleInterval = "day") -> Path:
    sub = OPTION_DAY_SUBDIR if interval == "day" else f"{OPTION_DAY_SUBDIR}_{interval}"
    return (cache_root or UPSTOX_CACHE_DIR) / "symbols" / sub


def parse_expiry(raw: Any) -> date | None:
    """Parse Upstox expiry (ISO date, or epoch seconds/ms)."""
    if raw is None or raw == "":
        return None
    if isinstance(raw, datetime):
        return raw.astimezone(IST).date() if raw.tzinfo else raw.date()
    if isinstance(raw, date) and not isinstance(raw, datetime):
        return raw
    if isinstance(raw, str):
        text = raw.strip()
        if re.match(r"^\d{4}-\d{2}-\d{2}", text):
            return date.fromisoformat(text[:10])
        if text.isdigit():
            raw = int(text)
        else:
            ts = pd.to_datetime(text, errors="coerce")
            if pd.isna(ts):
                return None
            return pd.Timestamp(ts).date()
    if isinstance(raw, (int, float)):
        ms = float(raw)
        if ms > 1e12:
            ms /= 1000.0
        return datetime.fromtimestamp(ms, tz=IST).date()
    return None


def option_candle_url(
    instrument_key: str,
    interval: CandleInterval,
    to_d: date,
    from_d: date,
    *,
    expired: bool,
    api_version: str = "auto",
) -> str:
    spec = interval if isinstance(interval, CandleSpec) else parse_candle_period(interval, api_version=api_version)
    enc_key = quote(instrument_key, safe="")
    if expired:
        if spec.api_version != "v2" or not spec.v2_interval:
            raise ValueError(
                "Expired option history is only on Upstox v2 "
                "(1minute, 30minute, day, week, month)."
            )
        return (
            f"{UPSTOX_BASE_URL}/expired-instruments/historical-candle/"
            f"{enc_key}/{spec.v2_interval}/{to_d.isoformat()}/{from_d.isoformat()}"
        )
    return historical_candle_url(instrument_key, spec, to_d, from_d)


def candles_to_option_dataframe(
    candles: Sequence[Sequence[Any]],
    cache_symbol: str,
    *,
    interval: CandleInterval = "day",
) -> pd.DataFrame:
    """OHLCV + open interest. Intraday rows keep ``datetime``."""
    intraday = _is_intraday_interval(interval)
    rows: list[dict[str, Any]] = []
    sym = option_cache_symbol(cache_symbol)
    for c in candles:
        if not c or len(c) < 6:
            continue
        ts = pd.to_datetime(c[0], errors="coerce")
        if pd.isna(ts):
            continue
        oi: float | None = None
        if len(c) > 6 and c[6] is not None and c[6] != "":
            try:
                oi = float(c[6])
            except (TypeError, ValueError):
                oi = None
        row: dict[str, Any] = {
            "date": ts.date(),
            "symbol": sym,
            "open": float(c[1]),
            "high": float(c[2]),
            "low": float(c[3]),
            "close": float(c[4]),
            "volume": float(c[5]),
            "oi": oi,
            "series": "OPT",
        }
        if intraday:
            row["datetime"] = ts
        rows.append(row)
    if not rows:
        cols = ["date", "symbol", "open", "high", "low", "close", "volume", "oi", "series"]
        if intraday:
            cols.insert(0, "datetime")
        return pd.DataFrame(columns=cols)
    out = pd.DataFrame(rows)
    if intraday:
        return out.sort_values("datetime").drop_duplicates("datetime", keep="last")
    return out.sort_values("date").drop_duplicates("date", keep="last")


def contract_from_raw(item: Mapping[str, Any], *, expired: bool) -> OptionContract | None:
    opt_type = str(item.get("instrument_type") or "").strip().upper()
    if opt_type not in OPTION_TYPES:
        return None
    trading = str(item.get("trading_symbol") or "").strip()
    key = str(item.get("instrument_key") or "").strip()
    if not trading or not key:
        return None
    expiry = parse_expiry(item.get("expiry"))
    if expiry is None:
        return None
    underlying = str(
        item.get("underlying_symbol") or item.get("asset_symbol") or item.get("name") or ""
    ).strip().upper()
    if not underlying:
        return None
    try:
        strike = float(item.get("strike_price"))
    except (TypeError, ValueError):
        return None
    lot_raw = item.get("lot_size")
    lot: int | None
    try:
        lot = int(lot_raw) if lot_raw is not None and lot_raw != "" else None
    except (TypeError, ValueError):
        lot = None
    return OptionContract(
        trading_symbol=trading.upper() if " " not in trading else trading,
        cache_symbol=option_cache_symbol(trading),
        instrument_key=key,
        underlying=underlying,
        underlying_key=str(item.get("underlying_key") or "").strip(),
        expiry=expiry,
        strike=strike,
        option_type=opt_type,
        lot_size=lot,
        weekly=bool(item.get("weekly")),
        expired=expired,
        segment=str(item.get("segment") or "NSE_FO"),
    )


def _contracts_from_payload(payload: Mapping[str, Any] | None, *, expired: bool) -> dict[str, OptionContract]:
    out: dict[str, OptionContract] = {}
    if not payload:
        return out
    raw = payload.get("contracts")
    if not isinstance(raw, dict):
        return out
    for _, item in raw.items():
        if not isinstance(item, Mapping):
            continue
        if "expiry" in item and not isinstance(item.get("expiry"), (date, datetime)):
            # Stored as ISO in our cache.
            pass
        c = _contract_from_cached_dict(item, expired=expired)
        if c is not None:
            out[c.cache_symbol] = c
    return out


def _contract_from_cached_dict(item: Mapping[str, Any], *, expired: bool) -> OptionContract | None:
    if "cache_symbol" not in item or "option_type" not in item:
        return contract_from_raw(item, expired=expired)
    opt_type = str(item.get("option_type") or "").strip().upper()
    if opt_type not in OPTION_TYPES:
        return contract_from_raw(item, expired=expired)
    trading = str(item.get("trading_symbol") or "").strip()
    key = str(item.get("instrument_key") or "").strip()
    expiry = parse_expiry(item.get("expiry"))
    underlying = str(item.get("underlying") or "").strip().upper()
    if not trading or not key or expiry is None or not underlying:
        return contract_from_raw(item, expired=expired)
    try:
        strike = float(item.get("strike") if item.get("strike") is not None else item.get("strike_price"))
    except (TypeError, ValueError):
        return None
    lot_raw = item.get("lot_size")
    try:
        lot = int(lot_raw) if lot_raw is not None and lot_raw != "" else None
    except (TypeError, ValueError):
        lot = None
    cache_sym = str(item.get("cache_symbol") or option_cache_symbol(trading))
    return OptionContract(
        trading_symbol=trading,
        cache_symbol=option_cache_symbol(cache_sym),
        instrument_key=key,
        underlying=underlying,
        underlying_key=str(item.get("underlying_key") or "").strip(),
        expiry=expiry,
        strike=strike,
        option_type=opt_type,
        lot_size=lot,
        weekly=bool(item.get("weekly")),
        expired=bool(item.get("expired", expired)),
        segment=str(item.get("segment") or "NSE_FO"),
    )


def _serialize_contracts(contracts: Mapping[str, OptionContract]) -> dict[str, Any]:
    return {
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "n_contracts": len(contracts),
        "contracts": {k: c.to_dict() for k, c in sorted(contracts.items())},
    }


def read_live_option_map(cache_root: Path) -> dict[str, OptionContract]:
    return _contracts_from_payload(read_json_cache(option_instruments_map_path(cache_root)), expired=False)


def read_expired_option_maps(cache_root: Path) -> dict[str, OptionContract]:
    root = cache_root / "instruments" / "nse_fo_opt_expired"
    if not root.is_dir():
        return {}
    out: dict[str, OptionContract] = {}
    for path in sorted(root.glob("*.json.gz")):
        out.update(_contracts_from_payload(read_json_cache(path), expired=True))
    return out


def read_all_option_contracts(cache_root: Path) -> dict[str, OptionContract]:
    """Disk-only merge: live map wins on cache_symbol collision."""
    merged = read_expired_option_maps(cache_root)
    merged.update(read_live_option_map(cache_root))
    return merged


def load_nse_fo_opt_map(client: UpstoxClient, *, refresh: bool = False) -> dict[str, OptionContract]:
    """Currently listed NSE CE/PE from the instruments dump (cached)."""
    path = option_instruments_map_path(client.cache_dir)
    if client.use_cache and not refresh and path.is_file():
        age_h = (time.time() - path.stat().st_mtime) / 3600.0
        if age_h <= client.instruments_ttl_hours:
            cached = read_live_option_map(client.cache_dir)
            if cached:
                return cached

    resp = client._http_get(NSE_INSTRUMENTS_URL, timeout=120.0, auth=False)
    if resp.status_code >= 400:
        raise UpstoxError(f"instruments download HTTP {resp.status_code}")
    items = json.loads(gzip.decompress(resp.content))
    mapping: dict[str, OptionContract] = {}
    for item in items:
        if not isinstance(item, Mapping):
            continue
        if item.get("segment") != "NSE_FO":
            continue
        c = contract_from_raw(item, expired=False)
        if c is not None:
            mapping[c.cache_symbol] = c
    if client.use_cache:
        write_json_cache(path, _serialize_contracts(mapping))
    return mapping


def filter_contracts(
    contracts: Mapping[str, OptionContract] | Sequence[OptionContract],
    *,
    underlying: str | None = None,
    expiry: date | None = None,
    option_type: str | None = None,
    strike: float | None = None,
    strike_min: float | None = None,
    strike_max: float | None = None,
    weekly: bool | None = None,
    symbols: Sequence[str] | None = None,
    prefix: str | None = None,
) -> list[OptionContract]:
    rows = list(contracts.values()) if isinstance(contracts, Mapping) else list(contracts)
    und = underlying.strip().upper() if underlying else None
    ot = option_type.strip().upper() if option_type else None
    if ot and ot not in OPTION_TYPES:
        raise ValueError(f"option_type must be CE or PE, got {option_type!r}")
    wanted: set[str] | None = None
    if symbols:
        wanted = {option_cache_symbol(s) for s in symbols if str(s).strip()}
        wanted.update(s.strip().upper() for s in symbols if str(s).strip())
    pref = prefix.strip().upper() if prefix else None
    out: list[OptionContract] = []
    for c in rows:
        if und and c.underlying != und:
            continue
        if expiry is not None and c.expiry != expiry:
            continue
        if ot and c.option_type != ot:
            continue
        if strike is not None and abs(c.strike - strike) > 1e-6:
            continue
        if strike_min is not None and c.strike < strike_min:
            continue
        if strike_max is not None and c.strike > strike_max:
            continue
        if weekly is not None and c.weekly != weekly:
            continue
        if wanted is not None and (
            c.cache_symbol not in wanted and c.trading_symbol.upper() not in wanted
        ):
            continue
        if pref and not (
            c.cache_symbol.startswith(pref)
            or c.trading_symbol.upper().startswith(pref)
            or c.underlying.startswith(pref)
        ):
            continue
        out.append(c)
    return sorted(out, key=lambda r: (r.underlying, r.expiry, r.strike, r.option_type, r.cache_symbol))


def resolve_underlying_key(
    underlying: str,
    *,
    contracts: Mapping[str, OptionContract] | None = None,
    client: UpstoxClient | None = None,
) -> str:
    und = underlying.strip().upper()
    if contracts:
        for c in contracts.values():
            if c.underlying == und and c.underlying_key:
                return c.underlying_key
    if und in INDEX_UNDERLYING_KEYS:
        return INDEX_UNDERLYING_KEYS[und]
    if client is not None:
        imap = client.load_nse_eq_map()
        key = imap.get(und)
        if key:
            return key
    raise UpstoxError(
        f"Unknown underlying {und!r}. Pass a listed FO name (NIFTY, RELIANCE, …) "
        "or sync live option instruments first."
    )


def clip_contract_window(contract: OptionContract, start: date, end: date) -> tuple[date, date] | None:
    last = min(end, contract.expiry, date.today())
    first = start
    if first > last:
        return None
    return first, last


def fetch_option_candles(
    client: UpstoxClient,
    instrument_key: str,
    from_d: date,
    to_d: date,
    *,
    interval: CandleInterval = "day",
    expired: bool = False,
    refresh_cache: bool = False,
    api_version: str = "auto",
) -> list[list[Any]]:
    spec = parse_candle_period(interval, api_version=api_version)
    cache_path = candle_api_cache_path(
        client.cache_dir, instrument_key, to_d, from_d, interval=spec.key
    )
    if client.use_cache and not refresh_cache:
        cached = read_json_cache(cache_path)
        if cached is not None:
            data = cached.get("data", {})
            candles = data.get("candles", [])
            return candles if isinstance(candles, list) else []

    url = option_candle_url(instrument_key, spec, to_d, from_d, expired=expired, api_version=spec.api_version)
    resp = client._http_get(url, timeout=60.0)
    if resp.status_code == 404:
        body: dict[str, Any] = {"status": "success", "data": {"candles": []}}
    elif resp.status_code >= 400:
        detail = resp.text[:400]
        if "UDAPI1149" in detail:
            raise UpstoxError(
                "Expired option candles require an Upstox Plus subscription (UDAPI1149). "
                f"{url}: {detail}"
            )
        raise UpstoxError(f"HTTP {resp.status_code} {url}: {detail}")
    else:
        body = resp.json()
    if client.use_cache:
        write_json_cache(cache_path, body)
    data = body.get("data", {})
    candles = data.get("candles", [])
    return candles if isinstance(candles, list) else []


def fetch_expired_expiries(
    client: UpstoxClient,
    underlying_key: str,
    *,
    refresh_cache: bool = False,
) -> list[date]:
    path = expired_expiries_path(client.cache_dir, underlying_key)
    if client.use_cache and not refresh_cache:
        cached = read_json_cache(path)
        if cached and isinstance(cached.get("expiries"), list):
            out: list[date] = []
            for raw in cached["expiries"]:
                d = parse_expiry(raw)
                if d is not None:
                    out.append(d)
            return out

    enc = quote(underlying_key, safe="")
    url = f"{UPSTOX_BASE_URL}/expired-instruments/expiries?instrument_key={enc}"
    resp = client._http_get(url, timeout=60.0)
    if resp.status_code >= 400:
        detail = resp.text[:400]
        if "UDAPI1149" in detail:
            raise UpstoxError(
                "Expired option expiries require an Upstox Plus subscription (UDAPI1149). "
                f"{detail}"
            )
        raise UpstoxError(f"HTTP {resp.status_code} {url}: {detail}")
    body = resp.json()
    raw_list = body.get("data") if isinstance(body, dict) else None
    expiries: list[date] = []
    if isinstance(raw_list, list):
        for raw in raw_list:
            d = parse_expiry(raw)
            if d is not None:
                expiries.append(d)
    if client.use_cache:
        write_json_cache(
            path,
            {
                "fetched_at": datetime.now(timezone.utc).isoformat(),
                "underlying_key": underlying_key,
                "expiries": [d.isoformat() for d in expiries],
            },
        )
    return expiries


def fetch_expired_option_contracts(
    client: UpstoxClient,
    underlying_key: str,
    expiry: date,
    *,
    refresh_cache: bool = False,
) -> dict[str, OptionContract]:
    und_guess = underlying_key.split("|")[-1]
    # Prefer the FO name (NIFTY) over "Nifty 50" for filenames.
    und_for_path = next(
        (name for name, key in INDEX_UNDERLYING_KEYS.items() if key == underlying_key),
        option_cache_symbol(und_guess),
    )
    path = expired_opt_contracts_path(client.cache_dir, und_for_path, expiry)
    if client.use_cache and not refresh_cache:
        cached = _contracts_from_payload(read_json_cache(path), expired=True)
        if cached:
            return cached

    enc = quote(underlying_key, safe="")
    url = (
        f"{UPSTOX_BASE_URL}/expired-instruments/option/contract"
        f"?instrument_key={enc}&expiry_date={expiry.isoformat()}"
    )
    resp = client._http_get(url, timeout=60.0)
    if resp.status_code >= 400:
        detail = resp.text[:400]
        if "UDAPI1149" in detail:
            raise UpstoxError(
                "Expired option contracts require an Upstox Plus subscription (UDAPI1149). "
                f"{detail}"
            )
        raise UpstoxError(f"HTTP {resp.status_code} {url}: {detail}")
    body = resp.json()
    mapping: dict[str, OptionContract] = {}
    rows = body.get("data") if isinstance(body, dict) else None
    if isinstance(rows, list):
        for item in rows:
            if not isinstance(item, Mapping):
                continue
            c = contract_from_raw(item, expired=True)
            if c is not None:
                mapping[c.cache_symbol] = c
    if client.use_cache:
        write_json_cache(path, _serialize_contracts(mapping))
    return mapping


def collect_option_contracts(
    client: UpstoxClient,
    *,
    underlying: str | None = None,
    symbols: Sequence[str] | None = None,
    expiry: date | None = None,
    option_type: str | None = None,
    strike: float | None = None,
    strike_min: float | None = None,
    strike_max: float | None = None,
    weekly: bool | None = None,
    include_expired: bool = False,
    refresh_instruments: bool = False,
) -> list[OptionContract]:
    live = load_nse_fo_opt_map(client, refresh=refresh_instruments)
    pool: dict[str, OptionContract] = dict(live)

    if include_expired:
        if not underlying:
            raise ValueError("--expired requires --underlying (e.g. NIFTY or RELIANCE)")
        und_key = resolve_underlying_key(underlying, contracts=live, client=client)
        expiries = fetch_expired_expiries(client, und_key, refresh_cache=refresh_instruments)
        if expiry is not None:
            expiries = [d for d in expiries if d == expiry]
        for exp in expiries:
            pool.update(
                fetch_expired_option_contracts(
                    client, und_key, exp, refresh_cache=refresh_instruments
                )
            )
        # Live rows win if the same cache_symbol is still listed.
        pool.update(live)

    return filter_contracts(
        pool,
        underlying=underlying,
        expiry=expiry,
        option_type=option_type,
        strike=strike,
        strike_min=strike_min,
        strike_max=strike_max,
        weekly=weekly,
        symbols=symbols,
    )


def sync_option_contract(
    client: UpstoxClient,
    contract: OptionContract,
    start: date,
    end: date,
    *,
    interval: CandleInterval = "day",
    refresh_cache: bool = False,
    api_version: str = "auto",
    max_missing_days: int | None = None,
) -> dict[str, Any]:
    spec = parse_candle_period(interval, api_version=api_version)
    interval = spec.key
    window = clip_contract_window(contract, start, end)
    meta = {
        "symbol": contract.cache_symbol,
        "trading_symbol": contract.trading_symbol,
        "underlying": contract.underlying,
        "expiry": contract.expiry.isoformat(),
        "strike": contract.strike,
        "option_type": contract.option_type,
        "expired": contract.expired,
        "interval": interval,
        "api_version": spec.api_version,
        "instrument_key": contract.instrument_key,
    }
    if contract.expired and spec.api_version != "v2":
        return {
            **meta,
            "status": "bad_request",
            "error": "Expired option history is only on Upstox v2 (1minute, 30minute, day, week, month).",
            "rows": 0,
            "api_calls": 0,
        }
    if window is None:
        return {**meta, "status": "out_of_range", "rows": 0, "api_calls": 0}
    start_d, end_d = window
    out_path = option_history_path(client.cache_dir, contract.cache_symbol, interval=interval)
    existing = pd.DataFrame()
    intraday = _is_intraday_interval(interval)
    if out_path.is_file():
        existing = pd.read_parquet(out_path)
        if intraday and "datetime" in existing.columns:
            existing["datetime"] = pd.to_datetime(existing["datetime"], errors="coerce")
        if "date" in existing.columns:
            existing["date"] = pd.to_datetime(existing["date"]).dt.date

    ranges_to_fetch, leftover = windows_to_fetch(
        existing,
        start_d,
        end_d,
        spec=spec,
        refresh_cache=refresh_cache,
        max_missing_days=max_missing_days,
    )
    if not ranges_to_fetch and leftover:
        return {
            **meta,
            "status": "partial",
            "rows": len(existing),
            "path": str(out_path),
            "api_calls": 0,
            **_pending_fields(leftover),
        }
    if not ranges_to_fetch and not existing.empty:
        return {
            **meta,
            "status": "cached",
            "rows": len(existing),
            "path": str(out_path),
            "api_calls": 0,
        }

    frames = [existing] if not existing.empty else []
    api_calls = 0
    n_fetch = len(ranges_to_fetch)
    for i, (a, b) in enumerate(ranges_to_fetch, 1):
        if n_fetch > 1 and (intraday or n_fetch > 4):
            print(
                f"  {contract.cache_symbol} [{i}/{n_fetch}] gap {a} .. {b}",
                file=sys.stderr,
                flush=True,
            )
        fetch_from, fetch_to = a, b
        if not refresh_cache and read_json_cache(
            candle_api_cache_path(
                client.cache_dir,
                contract.instrument_key,
                fetch_to,
                fetch_from,
                interval=interval,
            )
        ) is None:
            api_calls += 1
        candles = fetch_option_candles(
            client,
            contract.instrument_key,
            fetch_from,
            fetch_to,
            interval=interval,
            expired=contract.expired,
            refresh_cache=refresh_cache,
            api_version=spec.api_version,
        )
        chunk = candles_to_option_dataframe(
            candles, contract.cache_symbol, interval=interval
        )
        if not chunk.empty:
            frames.append(chunk)

    if not frames:
        return {
            **meta,
            "status": "partial" if leftover else "no_rows",
            "rows": 0,
            "path": str(out_path),
            "api_calls": api_calls,
            **_pending_fields(leftover),
        }

    merged = pd.concat(frames, ignore_index=True)
    if intraday:
        merged["datetime"] = _normalize_bar_datetimes(merged["datetime"])
        merged["date"] = pd.to_datetime(merged["date"]).dt.date
        merged = merged.dropna(subset=["datetime"]).sort_values("datetime")
        merged = merged.drop_duplicates("datetime", keep="last")
        first = str(merged["datetime"].min())
        last = str(merged["datetime"].max())
    else:
        merged["date"] = pd.to_datetime(merged["date"]).dt.date
        merged = merged.sort_values("date").drop_duplicates("date", keep="last")
        first = str(merged["date"].min())
        last = str(merged["date"].max())
    out_path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.Table.from_pandas(merged, preserve_index=False), out_path, compression="snappy")
    return {
        **meta,
        "status": "partial" if leftover else "updated",
        "rows": len(merged),
        "path": str(out_path),
        "first": first,
        "last": last,
        "api_calls": api_calls,
        **_pending_fields(leftover),
    }


def sync_upstox_options(
    *,
    client: UpstoxClient | None = None,
    underlying: str | None = None,
    symbols: Sequence[str] | None = None,
    expiry: date | None = None,
    option_type: str | None = None,
    strike: float | None = None,
    strike_min: float | None = None,
    strike_max: float | None = None,
    weekly: bool | None = None,
    include_expired: bool = False,
    start: date | None = None,
    end: date | None = None,
    interval: CandleInterval = "day",
    max_contracts: int | None = None,
    refresh_cache: bool = False,
    refresh_instruments: bool = False,
    dry_run: bool = False,
    show_progress: bool = True,
) -> pd.DataFrame:
    """Sync matching NSE option contracts into ``raw/upstox/symbols/nse_fo_opt*``."""
    if not underlying and not symbols:
        raise ValueError("Provide --underlying and/or --symbol/--symbols")
    client = client or UpstoxClient()
    end_d = end or date.today()
    start_d = start or (end_d - timedelta(days=365))
    if start_d > end_d:
        raise ValueError("start must be on or before end")

    contracts = collect_option_contracts(
        client,
        underlying=underlying,
        symbols=symbols,
        expiry=expiry,
        option_type=option_type,
        strike=strike,
        strike_min=strike_min,
        strike_max=strike_max,
        weekly=weekly,
        include_expired=include_expired,
        refresh_instruments=refresh_instruments,
    )
    if max_contracts is not None:
        contracts = contracts[: int(max_contracts)]

    if dry_run:
        rows = [
            {
                "symbol": c.cache_symbol,
                "trading_symbol": c.trading_symbol,
                "underlying": c.underlying,
                "expiry": c.expiry.isoformat(),
                "strike": c.strike,
                "option_type": c.option_type,
                "expired": c.expired,
                "instrument_key": c.instrument_key,
                "status": "plan",
            }
            for c in contracts
        ]
        return pd.DataFrame(rows)

    try:
        from tqdm.auto import tqdm as _tqdm
    except ImportError:  # pragma: no cover
        _tqdm = None  # type: ignore

    iterable: Iterable[OptionContract] = contracts
    if show_progress and _tqdm is not None:
        iterable = _tqdm(contracts, desc=f"Upstox options ({interval})", unit="opt")

    out_rows: list[dict[str, Any]] = []
    for c in iterable:
        try:
            out_rows.append(
                sync_option_contract(
                    client,
                    c,
                    start_d,
                    end_d,
                    interval=interval,
                    refresh_cache=refresh_cache,
                )
            )
        except UpstoxError as exc:
            out_rows.append(
                {
                    "symbol": c.cache_symbol,
                    "trading_symbol": c.trading_symbol,
                    "underlying": c.underlying,
                    "status": f"error:{exc}",
                    "rows": 0,
                    "api_calls": 0,
                    "interval": interval,
                }
            )
    return pd.DataFrame(out_rows)
