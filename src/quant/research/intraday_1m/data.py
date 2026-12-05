"""Load NSE 1m panel from MarketSense MCP and data-quality checks."""

from __future__ import annotations

import json
import urllib.request
from dataclasses import dataclass
from typing import Any

import numpy as np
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


def _fetch_symbol(mcp: str, symbol: str, limit: int = 120_000) -> pd.DataFrame:
    url = f"{mcp.rstrip('/')}/api/minute/{symbol}?limit={limit}"
    req = urllib.request.Request(url, headers={"User-Agent": "quant-intraday-research/1.0"})
    with urllib.request.urlopen(req, timeout=300) as resp:
        bars = json.load(resp).get("bars") or []
    if not bars:
        return pd.DataFrame()
    df = pd.DataFrame(bars)
    df["datetime"] = pd.to_datetime(df["datetime"], utc=True).dt.tz_convert("Asia/Kolkata")
    df = df.sort_values("datetime").reset_index(drop=True)
    df["symbol"] = symbol
    return df


def load_panel_minute(
    symbols: list[str] | None = None,
    *,
    mcp: str = MCP_DEFAULT,
) -> pd.DataFrame:
    syms = symbols or PANEL_DEFAULT
    frames = []
    for s in syms:
        df = _fetch_symbol(mcp, s)
        if not df.empty:
            frames.append(df)
    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True)


@dataclass
class QaSummary:
    symbol: str
    n_bars: int
    first_dt: str
    last_dt: str
    n_sessions: int
    dup_ts: int
    zero_vol: int
    zero_range: int
    gap_minutes_max: float
    abnormal_jump_pct: int  # |1m ret| > 3%


def qa_panel(df: pd.DataFrame) -> tuple[list[QaSummary], dict[str, Any]]:
    summaries: list[QaSummary] = []
    for sym, g in df.groupby("symbol", sort=True):
        g = g.sort_values("datetime")
        dup = int(g.duplicated("datetime").sum())
        zv = int((g["volume"] <= 0).sum())
        zr = int((g["high"] <= g["low"]).sum())
        mins = g["datetime"].diff().dt.total_seconds().div(60)
        gap_max = float(mins.max()) if len(mins) else 0.0
        ret = g["close"].pct_change()
        abn = int((ret.abs() > 0.03).sum())
        summaries.append(
            QaSummary(
                sym,
                len(g),
                str(g["datetime"].min()),
                str(g["datetime"].max()),
                g["datetime"].dt.date.nunique(),
                dup,
                zv,
                zr,
                gap_max,
                abn,
            )
        )
    global_info = {
        "symbols": int(df["symbol"].nunique()),
        "total_bars": int(len(df)),
        "date_min": str(df["datetime"].min()),
        "date_max": str(df["datetime"].max()),
    }
    return summaries, global_info


def add_session_columns(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["session_date"] = out["datetime"].dt.date
    out["minute_of_day"] = out["datetime"].dt.hour * 60 + out["datetime"].dt.minute
    return out