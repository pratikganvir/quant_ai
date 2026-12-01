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
    get_key_ratios,
    get_share_holdings,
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
from quant.data.upstox_fundamentals import FUNDAMENTAL_RESOURCES, fundamentals_root
from quant.data.upstox_options import option_symbols_dir

server = MCPServer(
    "quant-monthly",
    title="Quant NSE OHLCV Cache",
    description=(
        "Cached Upstox monthly (nse_month/), daily (nse/), 1-minute (nse_1minute/), "
        "and NSE F&O options (nse_fo_opt/) OHLCV under QUANT_DATA_DIR/raw/upstox/symbols/."
    ),
    instructions=(
        "Monthly: list_available_stocks + get_monthly_ohlcv. "
        "Daily: list_daily_stocks + get_daily_ohlcv. "
        "1-minute: list_minute_stocks + get_minute_ohlcv (populate via scripts/sync_upstox_nse_minute.py). "
        "Options: list_option_underlyings, list_options, get_option_ohlcv "
        "(populate via scripts/sync_upstox_nse_options.py). "
        "Fundamentals: list_fundamentals_stocks + get_fundamentals (cache from sync_upstox_fundamentals). "
        "Key ratios: list_key_ratios_stocks + get_key_ratios. "
        "Share holdings: list_share_holdings_stocks + get_share_holdings. "
        "REST: GET /api/stocks?interval=monthly|daily|minute, /api/monthly/{symbol}, /api/daily/{symbol}, "
        "/api/minute/{symbol}, "
        "/api/option-underlyings, /api/options, /api/options/{symbol}, "
        "/api/fundamentals/stocks, /api/fundamentals/{symbol}/{resource}, "
        "/api/key-ratios/stocks, /api/key-ratios/{symbol}, "
        "/api/share-holdings/stocks, /api/share-holdings/{symbol}."
    ),
    version="1.4.0",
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
    description="Return cached monthly candles for one NSE symbol (optional date range, tail limit).",
)
def get_monthly_ohlcv(
    symbol: str,
    date_start: str | None = None,
    date_end: str | None = None,
    limit: int | None = 500,
) -> dict:
    sym = symbol.strip().upper()
    bars = get_monthly_bars(sym, date_start=date_start, date_end=date_end, limit=limit)
    return {"symbol": sym, "count": len(bars), "bars": bars}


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
    description="Return cached daily candles for one NSE symbol (optional date range, tail limit).",
)
def get_daily_ohlcv(
    symbol: str,
    date_start: str | None = None,
    date_end: str | None = None,
    limit: int | None = 500,
) -> dict:
    sym = symbol.strip().upper()
    bars = get_daily_bars(sym, date_start=date_start, date_end=date_end, limit=limit)
    return {"symbol": sym, "count": len(bars), "bars": bars}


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
    description="Return cached 1-minute candles for one NSE symbol (optional datetime/date range, tail limit).",
)
def get_minute_ohlcv(
    symbol: str,
    date_start: str | None = None,
    date_end: str | None = None,
    limit: int | None = 5000,
) -> dict:
    sym = symbol.strip().upper()
    bars = get_minute_bars(sym, date_start=date_start, date_end=date_end, limit=limit)
    return {"symbol": sym, "count": len(bars), "bars": bars}


def _option_interval(raw: str | None) -> str:
    value = (raw or "day").strip().lower()
    if value in ("minute", "1minute", "1m", "m1"):
        return "1minute"
    if value in ("30minute", "30m"):
        return "30minute"
    return "day"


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
) -> dict:
    iv = _option_interval(interval)
    try:
        bars, contract = get_option_bars(
            symbol,
            date_start=date_start,
            date_end=date_end,
            limit=limit,
            interval=iv,
        )
    except FileNotFoundError as exc:
        return {"symbol": symbol.strip().upper(), "error": str(exc), "status": "missing"}
    payload = {
        "symbol": (contract.cache_symbol if contract else symbol.strip().upper()),
        "count": len(bars),
        "interval": iv,
        "bars": bars,
        "status": "ok",
    }
    payload.update(_contract_meta(contract))
    return payload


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


@server.tool(
    title="Get fundamentals",
    description=(
        "Return cached Upstox fundamentals for one symbol. "
        f"resource one of: {', '.join(FUNDAMENTAL_RESOURCES)}."
    ),
)
def get_fundamentals_tool(
    symbol: str,
    resource: str = "profile",
) -> dict:
    sym = symbol.strip().upper()
    res = resource.strip().lower()
    try:
        data = get_fundamentals(sym, res)
    except FileNotFoundError as exc:
        return {"symbol": sym, "resource": res, "error": str(exc), "status": "missing"}
    except ValueError as exc:
        return {"symbol": sym, "resource": res, "error": str(exc), "status": "bad_request"}
    return {"symbol": sym, "resource": res, "status": data.get("status", "ok"), "data": data.get("data"), "meta": data.get("_meta")}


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
def get_key_ratios_tool(symbol: str) -> dict:
    sym = symbol.strip().upper()
    try:
        data = get_key_ratios(sym)
    except FileNotFoundError as exc:
        return {"symbol": sym, "error": str(exc), "status": "missing"}
    return {
        "symbol": sym,
        "status": data.get("status", "ok"),
        "data": data.get("data"),
        "meta": data.get("_meta"),
    }


def _key_ratios_payload(symbol: str) -> dict:
    sym = symbol.strip().upper()
    data = get_key_ratios(sym)
    return {
        "symbol": sym,
        "status": data.get("status"),
        "data": data.get("data"),
        "meta": data.get("_meta"),
    }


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
def get_share_holdings_tool(symbol: str) -> dict:
    sym = symbol.strip().upper()
    try:
        data = get_share_holdings(sym)
    except FileNotFoundError as exc:
        return {"symbol": sym, "error": str(exc), "status": "missing"}
    return {
        "symbol": sym,
        "status": data.get("status", "ok"),
        "data": data.get("data"),
        "meta": data.get("_meta"),
    }


def _share_holdings_payload(symbol: str) -> dict:
    sym = symbol.strip().upper()
    data = get_share_holdings(sym)
    return {
        "symbol": sym,
        "status": data.get("status"),
        "data": data.get("data"),
        "meta": data.get("_meta"),
    }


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


@server.custom_route("/api/monthly/{symbol}", methods=["GET"], include_in_schema=True)
async def http_monthly_bars(request: Request) -> Response:
    symbol = request.path_params["symbol"]
    q = request.query_params
    try:
        bars = get_monthly_bars(
            symbol,
            date_start=q.get("start"),
            date_end=q.get("end"),
            limit=int(q["limit"]) if q.get("limit") else None,
        )
    except FileNotFoundError as exc:
        return JSONResponse({"error": str(exc)}, status_code=404)
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    return JSONResponse({"symbol": symbol.strip().upper(), "count": len(bars), "bars": bars})


@server.custom_route("/api/daily/{symbol}", methods=["GET"], include_in_schema=True)
async def http_daily_bars(request: Request) -> Response:
    symbol = request.path_params["symbol"]
    q = request.query_params
    try:
        bars = get_daily_bars(
            symbol,
            date_start=q.get("start"),
            date_end=q.get("end"),
            limit=int(q["limit"]) if q.get("limit") else None,
        )
    except FileNotFoundError as exc:
        return JSONResponse({"error": str(exc)}, status_code=404)
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    return JSONResponse({"symbol": symbol.strip().upper(), "count": len(bars), "bars": bars})


@server.custom_route("/api/option-underlyings", methods=["GET"], include_in_schema=True)
async def http_option_underlyings(request: Request) -> Response:
    iv = _option_interval(request.query_params.get("interval"))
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
    iv = _option_interval(q.get("interval"))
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
    iv = _option_interval(q.get("interval"))
    try:
        bars, contract = get_option_bars(
            symbol,
            date_start=q.get("start"),
            date_end=q.get("end"),
            limit=int(q["limit"]) if q.get("limit") else None,
            interval=iv,
        )
    except FileNotFoundError as exc:
        return JSONResponse({"error": str(exc)}, status_code=404)
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    payload = {
        "symbol": contract.cache_symbol if contract else symbol.strip().upper(),
        "count": len(bars),
        "interval": iv,
        "bars": bars,
    }
    payload.update(_contract_meta(contract))
    return JSONResponse(payload)


@server.custom_route("/api/minute/{symbol}", methods=["GET"], include_in_schema=True)
async def http_minute_bars(request: Request) -> Response:
    symbol = request.path_params["symbol"]
    q = request.query_params
    try:
        bars = get_minute_bars(
            symbol,
            date_start=q.get("start"),
            date_end=q.get("end"),
            limit=int(q["limit"]) if q.get("limit") else None,
        )
    except FileNotFoundError as exc:
        return JSONResponse({"error": str(exc)}, status_code=404)
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    return JSONResponse({"symbol": symbol.strip().upper(), "count": len(bars), "bars": bars})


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
    symbol = request.path_params["symbol"]
    try:
        payload = _key_ratios_payload(symbol)
    except FileNotFoundError as exc:
        return JSONResponse({"error": str(exc)}, status_code=404)
    return JSONResponse(payload)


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


@server.custom_route("/api/share-holdings/{symbol}", methods=["GET"], include_in_schema=True)
async def http_share_holdings(request: Request) -> Response:
    symbol = request.path_params["symbol"]
    try:
        payload = _share_holdings_payload(symbol)
    except FileNotFoundError as exc:
        return JSONResponse({"error": str(exc)}, status_code=404)
    return JSONResponse(payload)


@server.custom_route("/api/fundamentals/{symbol}/{resource}", methods=["GET"], include_in_schema=True)
async def http_fundamentals(request: Request) -> Response:
    symbol = request.path_params["symbol"]
    resource = request.path_params["resource"]
    try:
        data = get_fundamentals(symbol, resource)
    except FileNotFoundError as exc:
        return JSONResponse({"error": str(exc)}, status_code=404)
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    return JSONResponse(
        {
            "symbol": symbol.strip().upper(),
            "resource": resource.strip().lower(),
            "status": data.get("status"),
            "data": data.get("data"),
            "meta": data.get("_meta"),
        }
    )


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
    return p.parse_args()


async def _main() -> None:
    args = _parse_args()
    print(f"UPSTOX_CACHE_DIR={UPSTOX_CACHE_DIR}", file=sys.stderr)
    print(f"monthly_symbols={monthly_symbols_dir()}", file=sys.stderr)
    print(f"daily_symbols={daily_symbols_dir()}", file=sys.stderr)
    print(f"minute_symbols={minute_symbols_dir()}", file=sys.stderr)
    print(f"options_symbols={option_symbols_dir()}", file=sys.stderr)
    print(f"fundamentals={fundamentals_root()}", file=sys.stderr)
    if args.stdio:
        await server.run_stdio_async()
    elif args.http is not None:
        await server.run_streamable_http_async(
            host=args.host,
            port=args.http,
            json_response=True,
            transport_security=_streamable_http_transport_security(),
        )
    else:
        await server.run_sse_async(host=args.host, port=args.sse)


def main() -> None:
    asyncio.run(_main())


if __name__ == "__main__":
    main()