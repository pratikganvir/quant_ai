"""The research panel keeps months whose last session is already over."""

from datetime import date

import pandas as pd

from quant.data.monthly_panel import assemble_panel, month_is_closed


def test_a_finished_month_stays_and_the_open_month_is_left_out():
    today = date(2026, 12, 5)
    assert month_is_closed(date(2026, 11, 1), today)
    assert not month_is_closed(date(2026, 12, 1), today)


def test_an_open_month_is_dropped_from_the_panel(tmp_path):
    folder = tmp_path / "symbols" / "nse_month"
    folder.mkdir(parents=True)
    pd.DataFrame(
        {
            "date": ["2026-11-01", "2026-12-01"],
            "symbol": ["NIFTYBEES", "NIFTYBEES"],
            "open": [1.0, 2.0],
            "high": [1.0, 2.0],
            "low": [1.0, 2.0],
            "close": [296.04, 293.94],
            "volume": [10.0, 11.0],
        }
    ).to_parquet(folder / "NIFTYBEES.parquet", index=False)

    panel = assemble_panel(tmp_path, date(2026, 12, 5))

    assert panel["Date"].dt.strftime("%Y-%m").tolist() == ["2026-11"]
    assert panel["Close"].tolist() == [296.04]
