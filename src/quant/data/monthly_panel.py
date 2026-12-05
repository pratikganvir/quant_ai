"""Join per-symbol monthly bars into the research panel."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd

from quant.data.monthly_cache import monthly_symbols_dir
from quant.research.sticky_leader_schedule import last_session

COLUMNS = ["Date", "Symbol", "Open", "High", "Low", "Close", "Volume"]


def month_is_closed(stamp: date, today: date) -> bool:
    """True once the month's last cash session is a previous day."""
    return last_session(stamp.year, stamp.month) < today


def assemble_panel(cache_dir: Path, today: date) -> pd.DataFrame:
    """Stack symbol files and keep months that have already closed."""
    folder = monthly_symbols_dir(cache_dir)
    paths = sorted(folder.glob("*.parquet"))
    if not paths:
        raise FileNotFoundError(f"No monthly symbol files in {folder}")

    frames: list[pd.DataFrame] = []
    for path in paths:
        frame = pd.read_parquet(path)
        if frame.empty or "date" not in frame.columns:
            continue
        symbol: str | pd.Series = path.stem.upper()
        if "symbol" in frame.columns:
            symbol = frame["symbol"].astype(str).str.upper()
        frames.append(
            pd.DataFrame(
                {
                    "Date": pd.to_datetime(frame["date"], errors="coerce"),
                    "Symbol": symbol,
                    "Open": pd.to_numeric(frame["open"], errors="coerce"),
                    "High": pd.to_numeric(frame["high"], errors="coerce"),
                    "Low": pd.to_numeric(frame["low"], errors="coerce"),
                    "Close": pd.to_numeric(frame["close"], errors="coerce"),
                    "Volume": pd.to_numeric(frame["volume"], errors="coerce"),
                }
            )
        )
    if not frames:
        raise RuntimeError(f"Monthly files in {folder} had no bars")

    panel = pd.concat(frames, ignore_index=True)
    panel = panel.dropna(subset=["Date", "Symbol", "Close"])
    closed = panel["Date"].map(lambda stamp: month_is_closed(stamp.date(), today))
    panel = panel.loc[closed]
    panel = panel.drop_duplicates(["Date", "Symbol"], keep="last")
    panel = panel.sort_values(["Symbol", "Date"]).reset_index(drop=True)
    return panel[COLUMNS]


def write_panel(panel: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".parquet.tmp")
    panel.to_parquet(temporary, index=False)
    temporary.replace(path)
