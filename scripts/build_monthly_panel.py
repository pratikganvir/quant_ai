#!/usr/bin/env python3
"""Write the research panel from per-symbol monthly bars already on disk.

The sync script fills ``nse_month``. The notebook and the scanner read
``data/cache/full_universe_monthly.parquet``. This joins those symbol files
and leaves out a month whose last cash session has not finished.
"""

from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

_REPO = Path(__file__).resolve().parents[1]
_SRC = _REPO / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from quant.config import UPSTOX_CACHE_DIR  # noqa: E402
from quant.data.monthly_panel import assemble_panel, write_panel  # noqa: E402
from quant.research.sticky_leader_schedule import IST  # noqa: E402

PANEL = _REPO / "data" / "cache" / "full_universe_monthly.parquet"


def main() -> None:
    today = datetime.now(IST).date()
    panel = assemble_panel(UPSTOX_CACHE_DIR, today)
    write_panel(panel, PANEL)
    last = panel["Date"].max()
    bench = panel.loc[panel["Symbol"] == "NIFTYBEES"].sort_values("Date")
    close = float(bench["Close"].iloc[-1]) if not bench.empty else float("nan")
    print(
        f"Wrote {PANEL}: {panel['Symbol'].nunique()} symbols, "
        f"through {last:%B %Y}, NIFTYBEES close {close:.2f}."
    )


if __name__ == "__main__":
    main()
