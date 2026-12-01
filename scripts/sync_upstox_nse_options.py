#!/usr/bin/env python3
"""Sync NSE F&O option OHLCV from Upstox historical candles (cached per contract).

Live contracts come from the NSE instruments dump. Expired contracts use
Upstox Plus ``/v2/expired-instruments/*`` (~6 months of past expiries).

Idempotent: skips HTTP for ranges already in per-contract parquet or gzip API cache.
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

from quant.data.upstox import UpstoxClient, upstox_access_token  # noqa: E402
from quant.data.upstox_options import (  # noqa: E402
    OPTION_TYPES,
    collect_option_contracts,
    option_symbols_dir,
    sync_upstox_options,
)


def parse_date(raw: str) -> date:
    return datetime.strptime(raw, "%Y-%m-%d").date()


def resolve_symbols(*, symbol: str | None, symbols: str | None) -> list[str] | None:
    out: list[str] = []
    if symbol:
        out.append(symbol.strip())
    if symbols:
        out.extend(s.strip() for s in symbols.split(",") if s.strip())
    if not out:
        return None
    seen: set[str] = set()
    deduped: list[str] = []
    for s in out:
        key = s.upper()
        if key not in seen:
            seen.add(key)
            deduped.append(s)
    return deduped


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--underlying",
        type=str,
        default=None,
        metavar="NAME",
        help="FO underlying (e.g. NIFTY, BANKNIFTY, RELIANCE)",
    )
    parser.add_argument(
        "--symbol",
        type=str,
        default=None,
        metavar="CONTRACT",
        help="Single option trading symbol (e.g. RELIANCE24DEC2500CE)",
    )
    parser.add_argument(
        "--symbols",
        type=str,
        default=None,
        help="Comma-separated option trading symbols",
    )
    parser.add_argument("--start", type=parse_date, default=None, help="YYYY-MM-DD (inclusive)")
    parser.add_argument("--end", type=parse_date, default=None, help="YYYY-MM-DD inclusive (default: today)")
    parser.add_argument("--expiry", type=parse_date, default=None, help="Filter to this expiry YYYY-MM-DD")
    parser.add_argument(
        "--option-type",
        choices=sorted(OPTION_TYPES),
        default=None,
        help="CE or PE",
    )
    parser.add_argument("--strike", type=float, default=None, help="Exact strike")
    parser.add_argument("--strike-min", type=float, default=None, help="Inclusive strike floor")
    parser.add_argument("--strike-max", type=float, default=None, help="Inclusive strike cap")
    parser.add_argument(
        "--weekly-only",
        action="store_true",
        help="Only weekly contracts",
    )
    parser.add_argument(
        "--monthly-only",
        action="store_true",
        help="Only monthly (non-weekly) contracts",
    )
    parser.add_argument(
        "--interval",
        choices=("day", "1minute", "30minute"),
        default="day",
        help="Upstox candle interval (default: day)",
    )
    parser.add_argument(
        "--expired",
        action="store_true",
        help="Also pull expired contracts (Upstox Plus; requires --underlying)",
    )
    parser.add_argument("--max-contracts", type=int, default=None, help="Cap number of contracts")
    parser.add_argument("--refresh-cache", action="store_true", help="Re-fetch API even if gzip cache exists")
    parser.add_argument("--refresh-instruments", action="store_true", help="Re-download NSE FO instrument dump")
    parser.add_argument("--dry-run", action="store_true", help="List matching contracts; no candle HTTP")
    parser.add_argument(
        "--plan-only",
        action="store_true",
        help="Print matching contracts, then exit (no candle HTTP)",
    )
    parser.add_argument("--no-progress", action="store_true", help="Disable tqdm")
    args = parser.parse_args()

    symbols = resolve_symbols(symbol=args.symbol, symbols=args.symbols)
    if not args.underlying and not symbols:
        print("Provide --underlying and/or --symbol/--symbols", file=sys.stderr)
        sys.exit(1)
    if args.weekly_only and args.monthly_only:
        print("Use only one of --weekly-only / --monthly-only", file=sys.stderr)
        sys.exit(1)
    if args.expired and not args.underlying:
        print("--expired requires --underlying", file=sys.stderr)
        sys.exit(1)
    if args.expired and not upstox_access_token():
        print("Set UPSTOX_ACCESS_TOKEN or UPSTOX_API_KEY in .env (--expired uses Plus APIs)", file=sys.stderr)
        sys.exit(1)
    if not args.dry_run and not args.plan_only and not upstox_access_token():
        print("Set UPSTOX_ACCESS_TOKEN or UPSTOX_API_KEY in .env", file=sys.stderr)
        sys.exit(1)

    weekly: bool | None = True if args.weekly_only else (False if args.monthly_only else None)
    client = UpstoxClient()

    if args.plan_only or args.dry_run:
        if not upstox_access_token() and not args.dry_run:
            # plan-only still needs the instrument dump (unauthenticated URL) or a token for expired.
            pass
        try:
            contracts = collect_option_contracts(
                client,
                underlying=args.underlying.upper() if args.underlying else None,
                symbols=symbols,
                expiry=args.expiry,
                option_type=args.option_type,
                strike=args.strike,
                strike_min=args.strike_min,
                strike_max=args.strike_max,
                weekly=weekly,
                include_expired=args.expired,
                refresh_instruments=args.refresh_instruments,
            )
        except Exception as exc:
            print(str(exc), file=sys.stderr)
            sys.exit(1)
        if args.max_contracts is not None:
            contracts = contracts[: args.max_contracts]
        print(
            f"Plan options interval={args.interval} contracts={len(contracts)} "
            f"underlying={args.underlying or '*'} expiry={args.expiry or '*'} "
            f"expired={args.expired}"
        )
        for c in contracts[:40]:
            print(
                f"  {c.cache_symbol}  {c.underlying} {c.expiry} {c.strike:g} {c.option_type}"
                f"{' weekly' if c.weekly else ''}{' [expired]' if c.expired else ''}"
            )
        if len(contracts) > 40:
            print(f"  ... +{len(contracts) - 40} more")
        print(f"cache_dir={option_symbols_dir(client.cache_dir, interval=args.interval)}")
        if args.dry_run and not args.plan_only:
            print(f"Dry run: would sync {len(contracts)} contracts")
        return

    df = sync_upstox_options(
        client=client,
        underlying=args.underlying.upper() if args.underlying else None,
        symbols=symbols,
        expiry=args.expiry,
        option_type=args.option_type,
        strike=args.strike,
        strike_min=args.strike_min,
        strike_max=args.strike_max,
        weekly=weekly,
        include_expired=args.expired,
        start=args.start,
        end=args.end,
        interval=args.interval,
        max_contracts=args.max_contracts,
        refresh_cache=args.refresh_cache,
        refresh_instruments=args.refresh_instruments,
        show_progress=not args.no_progress,
    )
    if df.empty:
        print("No matching option contracts")
        return
    if "status" in df.columns:
        print(df["status"].value_counts().head(20).to_string())
    print(f"contracts={len(df)} cache={option_symbols_dir(client.cache_dir, interval=args.interval)}")


if __name__ == "__main__":
    main()
