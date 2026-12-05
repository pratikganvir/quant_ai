"""Chronological splits and performance metrics."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import numpy as np
import pandas as pd

CHRONO_SPLITS = {
    "train_end": date(2026, 6, 30),
    "val_end": date(2026, 9, 15),
    "test_start": date(2026, 9, 16),
}


@dataclass(frozen=True)
class Split:
    name: str
    start: date | None
    end: date | None


SPLITS = (
    Split("train", None, CHRONO_SPLITS["train_end"]),
    Split("val", date(2026, 7, 1), CHRONO_SPLITS["val_end"]),
    Split("test", CHRONO_SPLITS["test_start"], None),
)


def mask_split(session_dates: pd.Series, split: Split) -> np.ndarray:
    sd = pd.to_datetime(session_dates).dt.date
    m = np.ones(len(sd), dtype=bool)
    if split.start is not None:
        m &= (sd >= split.start).to_numpy()
    if split.end is not None:
        m &= (sd <= split.end).to_numpy()
    return m


def trade_metrics(net_rets: np.ndarray) -> dict[str, float]:
    if len(net_rets) == 0:
        return {
            "n": 0,
            "total": 0.0,
            "expectancy": 0.0,
            "win_rate": 0.0,
            "profit_factor": 0.0,
            "sharpe": 0.0,
            "max_dd": 0.0,
        }
    wins = net_rets[net_rets > 0]
    loss = net_rets[net_rets <= 0]
    gross_profit = float(wins.sum()) if len(wins) else 0.0
    gross_loss = float(-loss.sum()) if len(loss) else 0.0
    pf = gross_profit / gross_loss if gross_loss > 1e-12 else (float("inf") if gross_profit > 0 else 0.0)
    eq = np.cumsum(net_rets)
    peak = np.maximum.accumulate(eq)
    dd = eq - peak
    return {
        "n": float(len(net_rets)),
        "total": float(net_rets.sum()),
        "expectancy": float(net_rets.mean()),
        "win_rate": float((net_rets > 0).mean()),
        "profit_factor": float(pf),
        "sharpe": float(net_rets.mean() / (net_rets.std() + 1e-12) * np.sqrt(len(net_rets))),
        "max_dd": float(dd.min()),
    }