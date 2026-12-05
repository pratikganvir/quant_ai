"""Load daily panel from MarketSense MCP."""

from __future__ import annotations

import json
import urllib.request

import pandas as pd

MCP_DEFAULT = "https://mcp.marketsenseanalytics.com"

PANEL_DEFAULT = [
    "RELIANCE",
    "HDFCBANK",
    "ICICIBANK",
    "SBIN",
    "TCS",
    "INFY",
    "ITC",
    "HINDUNILVR",
    "BHARTIARTL",
    "TATASTEEL",
    "MARUTI",
    "KOTAKBANK",
    "LT",
]


def fetch_daily(mcp: str, symbol: str, limit: int = 20_000) -> pd.DataFrame:
    url = f"{mcp.rstrip('/')}/api/daily/{symbol}?limit={limit}"
    req = urllib.request.Request(url, headers={"User-Agent": "quant-daily-research/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            payload = json.load(resp)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return pd.DataFrame()
        raise
    bars = payload.get("bars") or []
    if not bars:
        return pd.DataFrame()
    df = pd.DataFrame(bars)
    df["date"] = pd.to_datetime(df["date"]).dt.date
    df["symbol"] = symbol
    return df.sort_values("date").reset_index(drop=True)


def load_panel_daily(symbols: list[str] | None = None, *, mcp: str = MCP_DEFAULT) -> pd.DataFrame:
    syms = symbols or PANEL_DEFAULT
    frames = [fetch_daily(mcp, s) for s in syms]
    frames = [f for f in frames if not f.empty]
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()