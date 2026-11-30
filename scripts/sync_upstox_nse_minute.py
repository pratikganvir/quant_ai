#!/usr/bin/env python3
"""Sync NSE 1-minute OHLCV for one symbol from Upstox historical candles (cached per symbol).

Upstox v2 retains roughly the last six months of 1-minute history; each API call covers at
most one calendar month ending at ``to_date``. Requires ``--symbol``, ``--start``, and ``--end``.

Idempotent: skips HTTP for ranges already in per-symbol parquet or gzip API cache.
"""

from __future__ import annotations

import argparse
import sys
from datetime import date, datetime
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]
_SRC = _REPO_ROOT / "src"
if _SRC.is_dir() and str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

import pandas as pd  # noqa: E402

from quant.data.minute_cache import MINUTE_INTERVAL  # noqa: E402
from quant.data.upstox import (  # noqa: E402
    UpstoxClient,
    max_inclusive_calendar_days,
    plan_symbol_sync,
    symbol_history_path,
    upstox_access_token,
)


def parse_date(raw: str) -> date:
    return datetime.strptime(raw, "%Y-%m-%d").date()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--symbol",
        type=str,
        required=True,
        metavar="TICKER",
        help="NSE symbol (e.g. RELIANCE)",
    )
    parser.add_argument("--start", type=parse_date, required=True, help="YYYY-MM-DD (inclusive)")
    parser.add_argument("--end", type=parse_date, required=True, help="YYYY-MM-DD inclusive")
    parser.add_argument("--refresh-cache", action="store_true", help="Re-fetch API even if gzip cache exists")
    parser.add_argument("--dry-run", action="store_true", help="Print sync plan only; no HTTP or parquet writes")
    parser.add_argument(
        "--plan-only",
        action="store_true",
        help="Print missing dates and API chunk plan, then exit (no HTTP)",
    )
    args = parser.parse_args()

    sym = args.symbol.strip().upper()
    start, end = args.start, args.end
    if start > end:
        print("--start must be on or before --end", file=sys.stderr)
        sys.exit(1)

    if not upstox_access_token():
        print("Set UPSTOX_ACCESS_TOKEN or UPSTOX_API_KEY in .env", file=sys.stderr)
        sys.exit(1)

    client = UpstoxClient()
    imap = client.load_nse_eq_map()
    inst = imap.get(sym)
    if not inst:
        print(f"Unknown NSE symbol: {sym}", file=sys.stderr)
        sys.exit(1)

    path = symbol_history_path(client.cache_dir, sym, interval=MINUTE_INTERVAL)
    existing = pd.DataFrame()
    if path.is_file():
        existing = pd.read_parquet(path)
        if "date" in existing.columns:
            existing["date"] = pd.to_datetime(existing["date"]).dt.date

    plan = plan_symbol_sync(
        client.cache_dir,
        inst,
        existing,
        start,
        end,
        interval=MINUTE_INTERVAL,
        refresh_cache=args.refresh_cache,
    )
    max_inc = max_inclusive_calendar_days(MINUTE_INTERVAL)
    print(f"Plan {sym} {start} .. {end} interval={MINUTE_INTERVAL} (max {max_inc}d/request)")
    print(
        f"  missing_weekdays={plan['n_missing_units']} api_chunks={plan['n_api_chunks']} "
        f"http_calls={plan['n_http_calls']}"
    )
    if args.plan_only or args.dry_run:
        if args.dry_run and not args.plan_only:
            print(f"Dry run: would sync {sym} {start} .. {end} ({MINUTE_INTERVAL})")
        return

    result = client.sync_symbol(sym, start, end, interval=MINUTE_INTERVAL, refresh_cache=args.refresh_cache)
    print(result)


if __name__ == "__main__":
    main()