"""Run Quant Upstox cache MCP server — monthly + daily (stdio, HTTP, or SSE)."""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path

_REPO = Path(__file__).resolve().parents[2]
_SRC = _REPO / "src"
if _SRC.is_dir() and str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings

from quant.config import UPSTOX_CACHE_DIR
from quant.data.daily_cache import (
    coverage_as_dicts as daily_coverage_as_dicts,
    daily_symbols_dir,
    get_daily_bars,
    list_daily_stock_coverage,
)
from quant.data.minute_cache import (
    coverage_as_dicts as minute_coverage_as_dicts,
    get_minute_bars,
    list_minute_stock_coverage,
    minute_symbols_dir,
)
from quant.data.fundamentals_cache import (
    fundamentals_coverage_as_dicts,
    get_fundamentals,
    list_stocks_with_fundamentals,
    list_stocks_with_key_ratios,
    list_stocks_with_share_holdings,
)
from quant.data.monthly_cache import (
    coverage_as_dicts,
    get_monthly_bars,
    list_monthly_stock_coverage,
    monthly_symbols_dir,
)
from quant.data.options_cache import (
    coverage_as_dicts as option_coverage_as_dicts,
    get_option_bars,
    list_option_coverage,
    list_option_underlyings as option_underlying_rows,
)
from quant.data.on_demand import (
    cache_covers_request,
    ensure_fundamentals,
    ensure_market_data,
    sync_public,
)
from quant.data.upstox import symbol_history_path
from quant.data.upstox_fundamentals import FUNDAMENTAL_RESOURCES, fundamentals_root, symbol_fundamental_path
from quant.data.upstox_options import option_history_path, option_symbols_dir

from quant.mcp_auth import McpTokenMiddleware, mcp_api_token

server = MCPServer(
    "quant-monthly",
    title="Quant NSE OHLCV Cache",
    description=(
        "Cached Upstox monthly (nse_month/), daily (nse/), 1-minute (nse_1minute/), "
        "and NSE F&O options (nse_fo_opt/) OHLCV under QUANT_DATA_DIR/raw/upstox/symbols/. "
        "sync_market_data and get_ohlcv fetch from Upstox when the requested window is not cached."
    ),
    instructions=(
        "Monthly: list_available_stocks + get_monthly_ohlcv. "
        "Daily: list_daily_stocks + get_daily_ohlcv. "
        "1-minute: list_minute_stocks + get_minute_ohlcv. "
        "Any instrument: sync_market_data or get_ohlcv(symbol, period, date_start, date_end). "
        "period is day, week, month, 1minute–300minute, or 1hour–5hour. "
        "api_version is auto (v2 for 1minute/30minute/day/week/month, v3 otherwise), v2, or v3. "
        "instrument is auto, equity, option, index, or instrument (with instrument_key). "
        "Read tools fetch from Upstox when the cache does not cover the request (fetch_if_missing=true). "
        "Options: list_option_underlyings, list_options, get_option_ohlcv. "
        "Fundamentals: list_fundamentals_stocks + get_fundamentals. "
        "Key ratios: list_key_ratios_stocks + get_key_ratios. "
        "Share holdings: list_share_holdings_stocks + get_share_holdings. "
        "REST requires Authorization: Bearer $QUANT_MCP_TOKEN (or X-API-Key). "
        "GET /health is public. GET /api/ohlcv and /api/sync fetch when missing. "
        "Also /api/stocks, /api/monthly/{symbol}, /api/daily/{symbol}, /api/minute/{symbol}, "
        "/api/options, /api/options/{symbol}, /api/fundamentals/{symbol}/{resource}."
    ),
    version="1.5.0",
)


def _equity_cache_path(symbol: str, period: str) -> Path:
    return symbol_history_path(UPSTOX_CACHE_DIR, symbol, interval=period)


def _fill_market_data(
    symbol: str,
    *,
    instrument: str,
    period: str,
    date_start: str | None,
    date_end: str | None,
    fetch: bool,
    cache_path: Path | None = None,
) -> dict | None:
    """Sync when the caller asked for a window or the cache file is absent."""
    if not fetch:
        return None
    if cache_path is not None and cache_covers_request(cache_path, date_start, date_end):
        return {"symbol": symbol, "period": period, "status": "cached", "api_calls": 0, "instrument": instrument}
    return ensure_market_data(
        symbol=symbol,
        instrument=instrument,
        period=period,
        date_start=date_start,
        date_end=date_end,
        include_bars=False,
    )


def _attach_sync(payload: dict, sync: dict | None) -> dict:
    public = sync_public(sync)
    if public:
        payload["sync"] = public
    return payload


def _bars_or_sync_error(symbol: str, sync: dict | None, exc: Exception) -> dict:
    public = sync_public(sync) or {}
    status = public.get("status") or "missing"
    return _attach_sync(
        {
            "symbol": symbol,
            "status": status,
            "error": public.get("error") or str(exc),
            "count": 0,
            "bars": [],
        },
        sync,
    )


@server.tool(
    title="List stocks with monthly data",
    description="Symbols that have a local Upstox monthly parquet cache (first/last bar, row count).",
)
def list_available_stocks() -> dict:
    rows = list_monthly_stock_coverage()
    return {
        "cache_dir": str(monthly_symbols_dir()),
        "count": len(rows),
        "stocks": coverage_as_dicts(rows),
    }


@server.tool(
    title="Get monthly OHLCV",
    description=(
        "Monthly candles for one NSE symbol. Fetches from Upstox when the cache does not cover "
        "the request (fetch_if_missing). Pass date_start and date_end to bound the sync."
    ),
)
def get_monthly_ohlcv(
    symbol: str,
    date_start: str | None = None,
    date_end: str | None = None,
    limit: int | None = 500,
    fetch_if_missing: bool = True,
) -> dict:
    sym = symbol.strip().upper()
    sync = _fill_market_data(
        sym,
        instrument="equity",
        period="month",
        date_start=date_start,
        date_end=date_end,
        fetch=fetch_if_missing,
        cache_path=_equity_cache_path(sym, "month"),
    )
    if sync and sync.get("status") == "bad_request":
        return _bars_or_sync_error(sym, sync, ValueError(sync.get("error") or "bad request"))
    try:
        bars = get_monthly_bars(sym, date_start=date_start, date_end=date_end, limit=limit)
    except FileNotFoundError as exc:
        return _bars_or_sync_error(sym, sync, exc)
    return _attach_sync({"symbol": sym, "count": len(bars), "bars": bars, "status": "ok"}, sync)


@server.tool(
    title="List stocks with daily data",
    description="Symbols that have a local Upstox daily parquet cache (first/last bar, row count).",
)
def list_daily_stocks() -> dict:
    rows = list_daily_stock_coverage()
    return {
        "cache_dir": str(daily_symbols_dir()),
        "count": len(rows),
        "stocks": daily_coverage_as_dicts(rows),
    }


@server.tool(
    title="Get daily OHLCV",
    description=(
        "Daily candles for one NSE symbol. Fetches from Upstox when the cache does not cover "
        "the request (fetch_if_missing). Pass date_start and date_end to bound the sync."
    ),
)
def get_daily_ohlcv(
    symbol: str,
    date_start: str | None = None,
    date_end: str | None = None,
    limit: int | None = 500,
    fetch_if_missing: bool = True,
) -> dict:
    sym = symbol.strip().upper()
    sync = _fill_market_data(
        sym,
        instrument="equity",
        period="day",
        date_start=date_start,
        date_end=date_end,
        fetch=fetch_if_missing,
        cache_path=_equity_cache_path(sym, "day"),
    )
    if sync and sync.get("status") == "bad_request":
        return _bars_or_sync_error(sym, sync, ValueError(sync.get("error") or "bad request"))
    try:
        bars = get_daily_bars(sym, date_start=date_start, date_end=date_end, limit=limit)
    except FileNotFoundError as exc:
        return _bars_or_sync_error(sym, sync, exc)
    return _attach_sync({"symbol": sym, "count": len(bars), "bars": bars, "status": "ok"}, sync)


@server.tool(
    title="List stocks with 1-minute data",
    description="Symbols that have a local Upstox 1-minute parquet cache (first/last bar, row count).",
)
def list_minute_stocks() -> dict:
    rows = list_minute_stock_coverage()
    return {
        "cache_dir": str(minute_symbols_dir()),
        "count": len(rows),
        "stocks": minute_coverage_as_dicts(rows),
    }


@server.tool(
    title="Get 1-minute OHLCV",
    description=(
        "1-minute candles for one NSE symbol. Fetches from Upstox only for dates in the "
        "requested window that are not already cached. One call requests at most 120 missing "
        "days; cached bars in that window are kept and returned."
    ),
)
def get_minute_ohlcv(
    symbol: str,
    date_start: str | None = None,
    date_end: str | None = None,
    limit: int | None = 5000,
    fetch_if_missing: bool = True,
) -> dict:
    sym = symbol.strip().upper()
    sync = _fill_market_data(
        sym,
        instrument="equity",
        period="1minute",
        date_start=date_start,
        date_end=date_end,
        fetch=fetch_if_missing,
        cache_path=_equity_cache_path(sym, "1minute"),
    )
    if sync and sync.get("status") == "bad_request":
        return _bars_or_sync_error(sym, sync, ValueError(sync.get("error") or "bad request"))
    try:
        bars = get_minute_bars(sym, date_start=date_start, date_end=date_end, limit=limit)
    except FileNotFoundError as exc:
        return _bars_or_sync_error(sym, sync, exc)
    return _attach_sync({"symbol": sym, "count": len(bars), "bars": bars, "status": "ok"}, sync)


@server.tool(
    title="Sync market data",
    description=(
        "Fetch OHLCV for one stock, index, option, or Upstox instrument key and one period "
        "(day, week, month, 1–300 minute, 1–5 hour) when it is not already cached. "
        "api_version: auto (default), v2, or v3. auto uses Upstox v2 for 1minute, 30minute, day, week, "
        "and month, and v3 for every other candle. A date range fetches only dates missing "
        "inside that window and keeps bars already stored, including dates outside the window. "
        "instrument: auto (default), equity, option, index, or instrument. "
        "Pass instrument_key (for example NSE_INDEX|Nifty 50 or NSE_EQ|INE...) for any Upstox instrument. "
        "Returns a summary. Set include_bars to also return candles."
    ),
)
def sync_market_data(
    symbol: str | None = None,
    period: str = "day",
    date_start: str | None = None,
    date_end: str | None = None,
    instrument: str = "auto",
    instrument_key: str | None = None,
    api_version: str = "auto",
    refresh: bool = False,
    include_bars: bool = False,
    limit: int | None = None,
) -> dict:
    result = ensure_market_data(
        symbol=symbol,
        instrument_key=instrument_key,
        instrument=instrument,
        period=period,
        date_start=date_start,
        date_end=date_end,
        refresh=refresh,
        include_bars=include_bars,
        limit=limit,
        api_version=api_version,
    )
    if include_bars:
        bars = result.get("bars") or []
        public = sync_public(result) or {}
        public["count"] = len(bars)
        public["bars"] = bars
        return public
    return sync_public(result) or result


@server.tool(
    title="Get OHLCV",
    description=(
        "Candles for any NSE stock, index (NIFTY, BANKNIFTY, ...), option contract, or instrument_key. "
        "period: day, week, month, 1–300 minute, or 1–5 hour. "
        "api_version auto uses v2 for the legacy intervals and v3 otherwise. "
        "Syncs from Upstox only for days that are not already cached."
    ),
)
def get_ohlcv(
    symbol: str | None = None,
    period: str = "day",
    date_start: str | None = None,
    date_end: str | None = None,
    instrument: str = "auto",
    instrument_key: str | None = None,
    api_version: str = "auto",
    limit: int | None = 500,
    refresh: bool = False,
) -> dict:
    return sync_market_data(
        symbol=symbol,
        period=period,
        date_start=date_start,
        date_end=date_end,
        instrument=instrument,
        instrument_key=instrument_key,
        api_version=api_version,
        refresh=refresh,
        include_bars=True,
        limit=limit,
    )


def _option_interval(raw: str | None) -> str:
    from quant.data.on_demand import normalize_period

    if raw is None or str(raw).strip() == "":
        return "day"
    return normalize_period(raw)


def _parse_optional_float(raw: str | None) -> float | None:
    if raw is None or str(raw).strip() == "":
        return None
    return float(raw)


def _parse_optional_bool(raw: str | None) -> bool | None:
    if raw is None or str(raw).strip() == "":
        return None
    return str(raw).strip().lower() in ("1", "true", "yes", "on")


def _contract_meta(contract) -> dict:
    if contract is None:
        return {}
    return {
        "trading_symbol": contract.trading_symbol,
        "underlying": contract.underlying,
        "expiry": contract.expiry.isoformat(),
        "strike": contract.strike,
        "option_type": contract.option_type,
        "weekly": contract.weekly,
        "expired": contract.expired,
        "lot_size": contract.lot_size,
        "instrument_key": contract.instrument_key,
    }


@server.tool(
    title="List option underlyings",
    description="Underlyings with cached NSE F&O option contracts (NIFTY, RELIANCE, …).",
)
def list_option_underlyings(interval: str = "day") -> dict:
    iv = _option_interval(interval)
    rows = option_underlying_rows(interval=iv)
    return {
        "cache_dir": str(option_symbols_dir(interval=iv)),
        "interval": iv,
        "count": len(rows),
        "underlyings": rows,
    }


@server.tool(
    title="List option contracts",
    description=(
        "Cached NSE F&O option contracts. Filter by underlying, expiry (YYYY-MM-DD), "
        "option_type (CE/PE), strike, prefix. Populate via scripts/sync_upstox_nse_options.py."
    ),
)
def list_options(
    underlying: str | None = None,
    expiry: str | None = None,
    option_type: str | None = None,
    prefix: str | None = None,
    strike: float | None = None,
    strike_min: float | None = None,
    strike_max: float | None = None,
    weekly: bool | None = None,
    interval: str = "day",
    cached_only: bool = True,
    limit: int | None = 500,
) -> dict:
    iv = _option_interval(interval)
    rows = list_option_coverage(
        interval=iv,
        underlying=underlying,
        expiry=expiry,
        option_type=option_type,
        prefix=prefix,
        strike=strike,
        strike_min=strike_min,
        strike_max=strike_max,
        weekly=weekly,
        cached_only=cached_only,
    )
    total = len(rows)
    truncated = False
    if limit is not None and limit > 0 and total > limit:
        rows = rows[: int(limit)]
        truncated = True
    return {
        "cache_dir": str(option_symbols_dir(interval=iv)),
        "interval": iv,
        "count": len(rows),
        "total": total,
        "truncated": truncated,
        "options": option_coverage_as_dicts(rows),
    }


@server.tool(
    title="Get option OHLCV",
    description=(
        "Return cached NSE F&O option candles for one contract (trading symbol or cache id). "
        "Includes volume and open interest."
    ),
)
def get_option_ohlcv(
    symbol: str,
    date_start: str | None = None,
    date_end: str | None = None,
    limit: int | None = 500,
    interval: str = "day",
    fetch_if_missing: bool = True,
) -> dict:
    iv = _option_interval(interval)
    sym = symbol.strip().upper()
    sync = _fill_market_data(
        sym,
        instrument="option",
        period=iv,
        date_start=date_start,
        date_end=date_end,
        fetch=fetch_if_missing,
        cache_path=option_history_path(UPSTOX_CACHE_DIR, sym, interval=iv),
    )
    if sync and sync.get("status") == "bad_request":
        return _bars_or_sync_error(sym, sync, ValueError(sync.get("error") or "bad request"))
    try:
        bars, contract = get_option_bars(
            symbol,
            date_start=date_start,
            date_end=date_end,
            limit=limit,
            interval=iv,
        )
    except FileNotFoundError as exc:
        return _bars_or_sync_error(sym, sync, exc)
    payload = {
        "symbol": (contract.cache_symbol if contract else sym),
        "count": len(bars),
        "interval": iv,
        "bars": bars,
        "status": "ok",
    }
    payload.update(_contract_meta(contract))
    return _attach_sync(payload, sync)


@server.tool(
    title="List stocks with fundamentals",
    description="Symbols with cached Upstox fundamentals (profile, key-ratios, statements, etc.).",
)
def list_fundamentals_stocks() -> dict:
    rows = list_stocks_with_fundamentals()
    return {
        "cache_dir": str(fundamentals_root()),
        "count": len(rows),
        "stocks": fundamentals_coverage_as_dicts(rows),
        "resources": list(FUNDAMENTAL_RESOURCES),
    }


def _read_fundamental(symbol: str, resource: str, *, fetch: bool) -> dict:
    sym = symbol.strip().upper()
    res = resource.strip().lower()
    path = symbol_fundamental_path(sym, res, cache_dir=UPSTOX_CACHE_DIR)
    sync = None
    if fetch and not path.is_file():
        sync = ensure_fundamentals(sym, res)
        if sync.get("status") == "bad_request":
            return _attach_sync(
                {"symbol": sym, "resource": res, "status": "bad_request", "error": sync.get("error")},
                sync,
            )
    try:
        data = get_fundamentals(sym, res)
    except FileNotFoundError as exc:
        status = (sync or {}).get("status") or "missing"
        return _attach_sync(
            {
                "symbol": sym,
                "resource": res,
                "status": status,
                "error": (sync or {}).get("error") or str(exc),
            },
            sync,
        )
    except ValueError as exc:
        return {"symbol": sym, "resource": res, "status": "bad_request", "error": str(exc)}
    return _attach_sync(
        {
            "symbol": sym,
            "resource": res,
            "status": data.get("status", "ok"),
            "data": data.get("data"),
            "meta": data.get("_meta"),
        },
        sync,
    )


@server.tool(
    title="Get fundamentals",
    description=(
        "Upstox fundamentals for one symbol. Fetches that resource when the cache file is missing. "
        f"resource one of: {', '.join(FUNDAMENTAL_RESOURCES)}."
    ),
)
def get_fundamentals_tool(
    symbol: str,
    resource: str = "profile",
    fetch_if_missing: bool = True,
) -> dict:
    return _read_fundamental(symbol, resource, fetch=fetch_if_missing)


@server.tool(
    title="List stocks with key ratios",
    description="Symbols that have cached Upstox key-ratios (sync via sync_upstox_key_ratios).",
)
def list_key_ratios_stocks() -> dict:
    rows = list_stocks_with_key_ratios()
    return {
        "cache_dir": str(fundamentals_root()),
        "count": len(rows),
        "stocks": fundamentals_coverage_as_dicts(rows),
    }


@server.tool(
    title="Get key ratios",
    description="Return cached Upstox key-ratios for one NSE symbol.",
)
def get_key_ratios_tool(symbol: str, fetch_if_missing: bool = True) -> dict:
    return _read_fundamental(symbol, "key-ratios", fetch=fetch_if_missing)


def _key_ratios_payload(symbol: str, *, fetch: bool = True) -> dict:
    return _read_fundamental(symbol, "key-ratios", fetch=fetch)


@server.tool(
    title="List stocks with share holdings",
    description="Symbols that have cached Upstox share-holdings (sync via sync_upstox_share_holdings).",
)
def list_share_holdings_stocks() -> dict:
    rows = list_stocks_with_share_holdings()
    return {
        "cache_dir": str(fundamentals_root()),
        "count": len(rows),
        "stocks": fundamentals_coverage_as_dicts(rows),
    }


@server.tool(
    title="Get share holdings",
    description="Return cached Upstox share-holdings (promoter/FII/DII pattern) for one NSE symbol.",
)
def get_share_holdings_tool(symbol: str, fetch_if_missing: bool = True) -> dict:
    return _read_fundamental(symbol, "share-holdings", fetch=fetch_if_missing)


def _share_holdings_payload(symbol: str, *, fetch: bool = True) -> dict:
    return _read_fundamental(symbol, "share-holdings", fetch=fetch)


def _want_fetch(params) -> bool:
    raw = params.get("fetch")
    if raw is None or str(raw).strip() == "":
        return True
    return str(raw).strip().lower() not in ("0", "false", "no", "off")


def _query_limit(params) -> int | None:
    raw = params.get("limit")
    if raw is None or str(raw).strip() == "":
        return None
    return int(raw)


def _http_sync_failure(symbol: str, sync: dict | None, exc: Exception) -> Response:
    body = _bars_or_sync_error(symbol, sync, exc)
    status = body.get("status")
    if status == "bad_request":
        code = 400
    elif status in ("missing", "unknown_symbol", "out_of_range"):
        code = 404
    else:
        code = 502
    return JSONResponse(body, status_code=code)


def _http_equity_bars(symbol: str, request: Request, *, period: str, reader) -> Response:
    sym = symbol.strip().upper()
    q = request.query_params
    try:
        limit = _query_limit(q)
    except ValueError:
        return JSONResponse({"error": "limit must be an integer"}, status_code=400)
    sync = _fill_market_data(
        sym,
        instrument="equity",
        period=period,
        date_start=q.get("start"),
        date_end=q.get("end"),
        fetch=_want_fetch(q),
        cache_path=_equity_cache_path(sym, period),
    )
    if sync and sync.get("status") == "bad_request":
        return _http_sync_failure(sym, sync, ValueError(sync.get("error") or "bad request"))
    try:
        bars = reader(symbol, date_start=q.get("start"), date_end=q.get("end"), limit=limit)
    except FileNotFoundError as exc:
        return _http_sync_failure(sym, sync, exc)
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    return JSONResponse(_attach_sync({"symbol": sym, "count": len(bars), "bars": bars, "status": "ok"}, sync))


def _stock_interval(request: Request) -> str:
    raw = (request.query_params.get("interval") or "monthly").strip().lower()
    if raw in ("day", "daily", "d"):
        return "daily"
    if raw in ("minute", "1minute", "1m", "m1"):
        return "minute"
    return "monthly"


@server.custom_route("/health", methods=["GET"], include_in_schema=True)
async def health(_: Request) -> Response:
    return JSONResponse(
        {
            "status": "ok",
            "monthly_cache_dir": str(monthly_symbols_dir()),
            "daily_cache_dir": str(daily_symbols_dir()),
            "minute_cache_dir": str(minute_symbols_dir()),
            "options_cache_dir": str(option_symbols_dir()),
            "fundamentals_cache_dir": str(fundamentals_root()),
        }
    )


@server.custom_route("/api/stocks", methods=["GET"], include_in_schema=True)
async def http_list_stocks(request: Request) -> Response:
    prefix = (request.query_params.get("prefix") or "").strip().upper()
    interval = _stock_interval(request)
    if interval == "daily":
        rows = list_daily_stock_coverage()
        cache_dir = daily_symbols_dir()
        stocks = daily_coverage_as_dicts(rows)
    elif interval == "minute":
        rows = list_minute_stock_coverage()
        cache_dir = minute_symbols_dir()
        stocks = minute_coverage_as_dicts(rows)
    else:
        rows = list_monthly_stock_coverage()
        cache_dir = monthly_symbols_dir()
        stocks = coverage_as_dicts(rows)
    if prefix:
        stocks = [r for r in stocks if r["symbol"].startswith(prefix)]
    return JSONResponse(
        {
            "interval": interval,
            "cache_dir": str(cache_dir),
            "count": len(stocks),
            "stocks": stocks,
        }
    )


@server.custom_route("/api/sync", methods=["GET"], include_in_schema=True)
async def http_sync(request: Request) -> Response:
    q = request.query_params
    result = ensure_market_data(
        symbol=q.get("symbol"),
        instrument_key=q.get("instrument_key"),
        instrument=q.get("instrument") or "auto",
        period=q.get("period") or q.get("interval") or "day",
        date_start=q.get("start"),
        date_end=q.get("end"),
        refresh=_parse_optional_bool(q.get("refresh")) or False,
        include_bars=False,
        api_version=q.get("api_version") or q.get("api") or "auto",
    )
    code = 200
    if result.get("status") == "bad_request":
        code = 400
    elif result.get("status") in ("unknown_symbol", "out_of_range"):
        code = 404
    elif result.get("status") == "error":
        code = 502
    return JSONResponse(sync_public(result) or result, status_code=code)


@server.custom_route("/api/ohlcv", methods=["GET"], include_in_schema=True)
async def http_ohlcv(request: Request) -> Response:
    q = request.query_params
    try:
        limit = _query_limit(q)
    except ValueError:
        return JSONResponse({"error": "limit must be an integer"}, status_code=400)
    result = ensure_market_data(
        symbol=q.get("symbol"),
        instrument_key=q.get("instrument_key"),
        instrument=q.get("instrument") or "auto",
        period=q.get("period") or q.get("interval") or "day",
        date_start=q.get("start"),
        date_end=q.get("end"),
        refresh=_parse_optional_bool(q.get("refresh")) or False,
        include_bars=True,
        limit=limit if limit is not None else 500,
        api_version=q.get("api_version") or q.get("api") or "auto",
    )
    bars = result.get("bars") or []
    public = sync_public(result) or {}
    public["count"] = len(bars)
    public["bars"] = bars
    code = 200
    if result.get("status") == "bad_request":
        code = 400
    elif result.get("status") in ("unknown_symbol", "out_of_range"):
        code = 404
    elif result.get("status") == "error":
        code = 502
    return JSONResponse(public, status_code=code)


@server.custom_route("/api/monthly/{symbol}", methods=["GET"], include_in_schema=True)
async def http_monthly_bars(request: Request) -> Response:
    return _http_equity_bars(request.path_params["symbol"], request, period="month", reader=get_monthly_bars)


@server.custom_route("/api/daily/{symbol}", methods=["GET"], include_in_schema=True)
async def http_daily_bars(request: Request) -> Response:
    return _http_equity_bars(request.path_params["symbol"], request, period="day", reader=get_daily_bars)


@server.custom_route("/api/option-underlyings", methods=["GET"], include_in_schema=True)
async def http_option_underlyings(request: Request) -> Response:
    try:
        iv = _option_interval(request.query_params.get("interval"))
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    rows = option_underlying_rows(interval=iv)
    return JSONResponse(
        {
            "interval": iv,
            "cache_dir": str(option_symbols_dir(interval=iv)),
            "count": len(rows),
            "underlyings": rows,
        }
    )


@server.custom_route("/api/options", methods=["GET"], include_in_schema=True)
async def http_list_options(request: Request) -> Response:
    q = request.query_params
    try:
        iv = _option_interval(q.get("interval"))
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    cached_only = True
    if q.get("cached_only") is not None:
        cached_only = str(q.get("cached_only")).strip().lower() not in ("0", "false", "no", "off")
    weekly = _parse_optional_bool(q.get("weekly"))
    try:
        rows = list_option_coverage(
            interval=iv,
            underlying=(q.get("underlying") or None),
            expiry=(q.get("expiry") or None),
            option_type=(q.get("option_type") or q.get("type") or None),
            prefix=(q.get("prefix") or None),
            strike=_parse_optional_float(q.get("strike")),
            strike_min=_parse_optional_float(q.get("strike_min")),
            strike_max=_parse_optional_float(q.get("strike_max")),
            weekly=weekly,
            cached_only=cached_only,
        )
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    total = len(rows)
    limit_raw = q.get("limit")
    truncated = False
    if limit_raw:
        try:
            limit = int(limit_raw)
        except ValueError:
            return JSONResponse({"error": "limit must be an integer"}, status_code=400)
        if limit > 0 and total > limit:
            rows = rows[:limit]
            truncated = True
    return JSONResponse(
        {
            "interval": iv,
            "cache_dir": str(option_symbols_dir(interval=iv)),
            "count": len(rows),
            "total": total,
            "truncated": truncated,
            "options": option_coverage_as_dicts(rows),
        }
    )


@server.custom_route("/api/options/{symbol}", methods=["GET"], include_in_schema=True)
async def http_option_bars(request: Request) -> Response:
    symbol = request.path_params["symbol"]
    q = request.query_params
    try:
        iv = _option_interval(q.get("interval"))
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    sym = symbol.strip().upper()
    try:
        limit = _query_limit(q)
    except ValueError:
        return JSONResponse({"error": "limit must be an integer"}, status_code=400)
    sync = _fill_market_data(
        sym,
        instrument="option",
        period=iv,
        date_start=q.get("start"),
        date_end=q.get("end"),
        fetch=_want_fetch(q),
        cache_path=option_history_path(UPSTOX_CACHE_DIR, sym, interval=iv),
    )
    if sync and sync.get("status") == "bad_request":
        return _http_sync_failure(sym, sync, ValueError(sync.get("error") or "bad request"))
    try:
        bars, contract = get_option_bars(
            symbol,
            date_start=q.get("start"),
            date_end=q.get("end"),
            limit=limit,
            interval=iv,
        )
    except FileNotFoundError as exc:
        return _http_sync_failure(sym, sync, exc)
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    payload = {
        "symbol": contract.cache_symbol if contract else sym,
        "count": len(bars),
        "interval": iv,
        "bars": bars,
        "status": "ok",
    }
    payload.update(_contract_meta(contract))
    return JSONResponse(_attach_sync(payload, sync))


@server.custom_route("/api/minute/{symbol}", methods=["GET"], include_in_schema=True)
async def http_minute_bars(request: Request) -> Response:
    return _http_equity_bars(request.path_params["symbol"], request, period="1minute", reader=get_minute_bars)


@server.custom_route("/api/fundamentals/stocks", methods=["GET"], include_in_schema=True)
async def http_list_fundamentals(request: Request) -> Response:
    prefix = (request.query_params.get("prefix") or "").strip().upper()
    rows = list_stocks_with_fundamentals()
    stocks = fundamentals_coverage_as_dicts(rows)
    if prefix:
        stocks = [r for r in stocks if r["symbol"].startswith(prefix)]
    return JSONResponse(
        {
            "cache_dir": str(fundamentals_root()),
            "count": len(stocks),
            "resources": list(FUNDAMENTAL_RESOURCES),
            "stocks": stocks,
        }
    )


@server.custom_route("/api/key-ratios/stocks", methods=["GET"], include_in_schema=True)
async def http_list_key_ratios(request: Request) -> Response:
    prefix = (request.query_params.get("prefix") or "").strip().upper()
    rows = list_stocks_with_key_ratios()
    stocks = fundamentals_coverage_as_dicts(rows)
    if prefix:
        stocks = [r for r in stocks if r["symbol"].startswith(prefix)]
    return JSONResponse(
        {
            "cache_dir": str(fundamentals_root()),
            "count": len(stocks),
            "stocks": stocks,
        }
    )


@server.custom_route("/api/key-ratios/{symbol}", methods=["GET"], include_in_schema=True)
async def http_key_ratios(request: Request) -> Response:
    payload = _key_ratios_payload(request.path_params["symbol"], fetch=_want_fetch(request.query_params))
    return _fundamental_http(payload)


@server.custom_route("/api/share-holdings/stocks", methods=["GET"], include_in_schema=True)
async def http_list_share_holdings(request: Request) -> Response:
    prefix = (request.query_params.get("prefix") or "").strip().upper()
    rows = list_stocks_with_share_holdings()
    stocks = fundamentals_coverage_as_dicts(rows)
    if prefix:
        stocks = [r for r in stocks if r["symbol"].startswith(prefix)]
    return JSONResponse(
        {
            "cache_dir": str(fundamentals_root()),
            "count": len(stocks),
            "stocks": stocks,
        }
    )


def _fundamental_http(payload: dict) -> Response:
    status = payload.get("status")
    if status == "bad_request":
        code = 400
    elif status in ("missing", "unknown_symbol", "out_of_range"):
        code = 404
    elif status == "error":
        code = 502
    else:
        code = 200
    return JSONResponse(payload, status_code=code)


@server.custom_route("/api/share-holdings/{symbol}", methods=["GET"], include_in_schema=True)
async def http_share_holdings(request: Request) -> Response:
    payload = _share_holdings_payload(request.path_params["symbol"], fetch=_want_fetch(request.query_params))
    return _fundamental_http(payload)


@server.custom_route("/api/fundamentals/{symbol}/{resource}", methods=["GET"], include_in_schema=True)
async def http_fundamentals(request: Request) -> Response:
    payload = _read_fundamental(
        request.path_params["symbol"],
        request.path_params["resource"],
        fetch=_want_fetch(request.query_params),
    )
    return _fundamental_http(payload)


def _streamable_http_transport_security() -> TransportSecuritySettings | None:
    """Allow public Host headers when behind a reverse proxy (e.g. Cloudflare Tunnel)."""
    flag = os.environ.get("MCP_DISABLE_DNS_REBINDING", "").strip().lower()
    if flag in ("1", "true", "yes", "on"):
        return TransportSecuritySettings(enable_dns_rebinding_protection=False)

    extra = os.environ.get("MCP_ALLOWED_HOSTS", "").strip()
    if not extra:
        return None

    allowed_hosts = ["127.0.0.1:*", "localhost:*", "[::1]:*", "127.0.0.1", "localhost"]
    allowed_origins = ["http://127.0.0.1:*", "http://localhost:*", "http://[::1]:*"]
    for part in extra.split(","):
        host = part.strip()
        if not host:
            continue
        allowed_hosts.append(host)
        if ":*" not in host and ":" not in host:
            allowed_hosts.append(f"{host}:*")
        base = host.split(":")[0]
        allowed_origins.extend([f"https://{base}", f"https://{base}:*", f"http://{base}", f"http://{base}:*"])

    return TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=allowed_hosts,
        allowed_origins=allowed_origins,
    )


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--stdio", action="store_true", help="MCP over stdio (Cursor default)")
    g.add_argument(
        "--http",
        type=int,
        metavar="PORT",
        help="Streamable HTTP MCP + REST on PORT (path /mcp, routes /api/*)",
    )
    g.add_argument("--sse", type=int, metavar="PORT", help="Legacy SSE MCP on PORT")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument(
        "--insecure",
        action="store_true",
        help="Serve HTTP/SSE with no bearer token. Localhost only; do not expose this.",
    )
    return p.parse_args()


def _protect(app, *, insecure: bool):
    if insecure:
        print("WARNING: MCP authentication disabled (--insecure)", file=sys.stderr)
        return app
    token = mcp_api_token()
    if not token:
        print(
            "Set QUANT_MCP_TOKEN in the environment or .env. "
            "Refusing to listen without authentication. Pass --insecure only on localhost.",
            file=sys.stderr,
        )
        raise SystemExit(2)
    app.add_middleware(McpTokenMiddleware, token=token)
    print("MCP auth: Authorization: Bearer <QUANT_MCP_TOKEN> or X-API-Key", file=sys.stderr)
    return app


async def _serve(app, *, host: str, port: int) -> None:
    import uvicorn

    config = uvicorn.Config(app, host=host, port=port, log_level="info")
    await uvicorn.Server(config).serve()


async def _main() -> None:
    args = _parse_args()
    print(f"UPSTOX_CACHE_DIR={UPSTOX_CACHE_DIR}", file=sys.stderr)
    print(f"monthly_symbols={monthly_symbols_dir()}", file=sys.stderr)
    print(f"daily_symbols={daily_symbols_dir()}", file=sys.stderr)
    print(f"minute_symbols={minute_symbols_dir()}", file=sys.stderr)
    print(f"options_symbols={option_symbols_dir()}", file=sys.stderr)
    print(f"fundamentals={fundamentals_root()}", file=sys.stderr)
    if args.stdio:
        print("MCP auth: stdio is local-only and does not check QUANT_MCP_TOKEN", file=sys.stderr)
        await server.run_stdio_async()
        return
    security = _streamable_http_transport_security()
    if args.http is not None:
        app = server.streamable_http_app(
            json_response=True,
            transport_security=security,
            host=args.host,
        )
        await _serve(_protect(app, insecure=args.insecure), host=args.host, port=args.http)
        return
    app = server.sse_app(transport_security=security, host=args.host)
    await _serve(_protect(app, insecure=args.insecure), host=args.host, port=args.sse)


def main() -> None:
    asyncio.run(_main())


if __name__ == "__main__":
    main()