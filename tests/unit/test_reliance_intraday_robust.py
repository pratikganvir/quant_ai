"""RELIANCE robust intraday templates."""

from __future__ import annotations

from datetime import date

import pandas as pd

from quant.research.reliance_intraday_robust import run_weak_morning_break


def _mk_session(
    rows: list[tuple[str, float, float, float, float]],
    session_date: date,
) -> pd.DataFrame:
    out = []
    for dt, o, h, l, c in rows:
        out.append(
            {
                "datetime": pd.Timestamp(f"{session_date.isoformat()}T{dt}", tz="Asia/Kolkata"),
                "session_date": session_date,
                "open": o,
                "high": h,
                "low": l,
                "close": c,
                "volume": 1000.0,
            }
        )
    return pd.DataFrame(out)


def test_weak_morning_break_triggers_short():
    """Weak open and break below pre-10 low → short with stop hit."""
    sd = date(2026, 5, 12)
    open_px = 100.0
    # 09:15–09:59: weak morning (-0.5% by 09:59)
    rows: list[tuple[str, float, float, float, float]] = []
    rows.append(("09:15:00", open_px, open_px, open_px, open_px))
    for minute in range(16, 60):
        rows.append((f"09:{minute:02d}:00", 99.8, 99.9, 99.7, 99.75))
    rows.append(("09:59:00", 99.0, 99.2, 98.8, 99.5))  # morning ret vs open: 99.5/100 -1 = -0.5%
    for t in ("10:00:00", "10:01:00"):
        rows.append((t, 99.5, 99.6, 99.2, 99.4))
    rows.append(("10:02:00", 99.4, 99.4, 98.0, 98.0))  # close below range low
    rows.append(("10:03:00", 98.0, 98.6, 97.9, 98.5))  # stop at 98*1.005=98.49
    day = _mk_session(rows, sd)
    tr = run_weak_morning_break(day, morning_thresh=-0.002, stop_pct=0.005)
    assert tr is not None
    assert tr.side == "short"
    assert tr.gross < 0  # stopped out