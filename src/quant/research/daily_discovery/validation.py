"""Chronological splits and metrics."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class Split:
    name: str
    start: date | None
    end: date | None


SPLITS = (
    Split("train", date(2011, 1, 1), date(2018, 12, 31)),
    Split("val", date(2019, 1, 1), date(2021, 12, 31)),
    Split("test", date(2022, 1, 1), None),
)


def mask_dates(dates: pd.Series, split: Split) -> np.ndarray:
    d = pd.to_datetime(dates).dt.date
    m = np.ones(len(d), dtype=bool)
    if split.start:
        m &= (d >= split.start).to_numpy()
    if split.end:
        m &= (d <= split.end).to_numpy()
    return m


def trade_metrics(rets: np.ndarray) -> dict[str, float]:
    if len(rets) == 0:
        return {"n": 0, "expectancy": 0.0, "total": 0.0, "profit_factor": 0.0, "win_rate": 0.0, "sharpe": 0.0}
    wins = rets[rets > 0]
    losses = rets[rets <= 0]
    gp = float(wins.sum()) if len(wins) else 0.0
    gl = float(-losses.sum()) if len(losses) else 0.0
    pf = gp / gl if gl > 1e-12 else (float("inf") if gp > 0 else 0.0)
    return {
        "n": float(len(rets)),
        "expectancy": float(rets.mean()),
        "total": float(rets.sum()),
        "profit_factor": float(pf),
        "win_rate": float((rets > 0).mean()),
        "sharpe": float(rets.mean() / (rets.std() + 1e-12) * np.sqrt(len(rets))),
    }