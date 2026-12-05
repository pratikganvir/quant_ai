#!/usr/bin/env python3
"""Sync NSE 1-minute OHLCV for one symbol from Upstox historical candles (cached per symbol).

Upstox v2 returns 1-minute history only within each **calendar month** per request
(minimum API chunks: **one call per month** in the range). Use ``--year`` for a full
calendar year or ``--start`` / ``--end`` for an arbitrary range.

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
    calendar_year_range,
    expand_fetch_window,
    max_inclusive_calendar_days,
    plan_symbol_sync,
    symbol_history_path,
    upstox_access_token,
)


def parse_date(raw: str) -> date:
    return datetime.strptime(raw, "%Y-%m-%d").date()


def resolve_range(
    *,
    year: int | None,
    start: date | None,
    end: date | None,
) -> tuple[date, date]:
    if year is not None:
        if start is not None or end is not None:
            raise SystemExit("Use either --year or --start/--end, not both.")
        try:
            return calendar_year_range(year)
        except ValueError as exc:
            raise SystemExit(str(exc)) from exc
    if start is None or end is None:
        raise SystemExit("Provide --year YYYY or both --start and --end.")
    return start, end


def print_chunk_plan(
    plan: dict,
    *,
    interval: str,
    refresh_cache: bool,
    verbose: bool,
) -> None:
    http = plan.get("http_windows") or []
    print(f"  api_chunks={plan['n_api_chunks']} http_calls={plan['n_http_calls']}")
    if refresh_cache:
        print("  (--refresh-cache: all chunks may hit the network)")
    if not verbose:
        return
    for a, b in plan.get("api_chunks") or []:
        ff, ft = expand_fetch_window(a, b, interval=interval)
        cached = (a, b) not in {(row[0], row[1]) for row in http} and not refresh_cache
        tag = "cached" if cached else "fetch"
        print(f"    {tag}: gap {a}..{b} -> API {ff}..{ft}")
    for row in http:
        a, b, ff, ft = row
        print(f"    HTTP: gap {a}..{b} -> {ff}..{ft}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--symbol",
        type=str,
        required=True,
        metavar="TICKER",
        help="NSE symbol (e.g. RELIANCE)",
    )
    parser.add_argument(
        "--year",
        type=int,
        default=None,
        metavar="YYYY",
        help="Sync full calendar year (Jan 1 .. Dec 31, capped at today if current year)",
    )
    parser.add_argument("--start", type=parse_date, default=None, help="YYYY-MM-DD (inclusive)")
    parser.add_argument("--end", type=parse_date, default=None, help="YYYY-MM-DD inclusive")
    parser.add_argument("--refresh-cache", action="store_true", help="Re-fetch API even if gzip cache exists")
    parser.add_argument("--dry-run", action="store_true", help="Print sync plan only; no HTTP or parquet writes")
    parser.add_argument(
        "--plan-only",
        action="store_true",
        help="Print missing dates and API chunk plan, then exit (no HTTP)",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="List each calendar chunk and planned HTTP window",
    )
    args = parser.parse_args()

    sym = args.symbol.strip().upper()
    start, end = resolve_range(year=args.year, start=args.start, end=args.end)
    if start > end:
        print("Start must be on or before end", file=sys.stderr)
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
    year_note = f" (year {args.year})" if args.year is not None else ""
    print(
        f"Plan {sym}{year_note} {start} .. {end} interval={MINUTE_INTERVAL} "
        f"(max {max_inc}d/chunk, one Upstox call per calendar month when possible)"
    )
    print(f"  missing_weekdays={plan['n_missing_units']}")
    print_chunk_plan(
        plan,
        interval=MINUTE_INTERVAL,
        refresh_cache=args.refresh_cache,
        verbose=args.verbose or args.plan_only,
    )
    if args.plan_only or args.dry_run:
        if args.dry_run and not args.plan_only:
            print(f"Dry run: would sync {sym} {start} .. {end} ({MINUTE_INTERVAL})")
        return

    result = client.sync_symbol(sym, start, end, interval=MINUTE_INTERVAL, refresh_cache=args.refresh_cache)
    print(result)


if __name__ == "__main__":
    main()