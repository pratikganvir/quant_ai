#!/usr/bin/env python3
"""Replay the saved Nifty ITM call-sell rule. One lot, no parameter search."""

from __future__ import annotations

import json
import sys
from pathlib import Path

_SCRIPTS = Path(__file__).resolve().parent
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import search_nifty_ce_2026 as S  # noqa: E402

# Frozen. See strategies/nifty_itm_call_sell_trade_rules.md
RULE = S.Cfg("short", "trend_down", 20, 0.0, -0.02, 12, 0.60, 0.35, 0.0)


def main() -> None:
    market = S.load_market(S.CHAIN)
    result = S.simulate(market, RULE, keep=True)
    print(S.describe(RULE))
    print(json.dumps({"through_june": result["is"], "from_july": result["oos"], "all": result["book"]}, indent=2))
    for trade in result["trades"]:
        print(
            f"{trade['entry']} -> {trade['exit']}  {trade['strike']:.0f}  "
            f"{trade['entry_px']} -> {trade['exit_px']}  {trade['pnl']:+,.0f}  {trade['reason']}"
        )


if __name__ == "__main__":
    main()
