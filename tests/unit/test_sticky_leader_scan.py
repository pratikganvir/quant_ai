"""Sticky-leader month-end list: a held name stays after it leaves the top five."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from quant.research.sticky_leader_scan import scan_sticky_leader, sticky_leader_tables

PANEL = Path(__file__).resolve().parents[2] / "data" / "cache" / "full_universe_monthly.parquet"


def _panel(rows: list[tuple[str, str, float, float]]) -> pd.DataFrame:
    frame = pd.DataFrame(rows, columns=["Date", "Symbol", "Close", "Volume"])
    frame["Date"] = pd.to_datetime(frame["Date"])
    frame["Open"] = frame["Close"]
    frame["High"] = frame["Close"]
    frame["Low"] = frame["Close"]
    return frame


def _rising_market(months: int = 16) -> list[tuple[str, str, float, float]]:
    rows = []
    for i in range(months):
        stamp = f"{2006 + (i // 12):04d}-{(i % 12) + 1:02d}-01"
        rows.append((stamp, "NIFTYBEES", 100 + i, 1_000_000))
    return rows


def test_cash_account_takes_the_five_names_above_their_own_average():
    rows = _rising_market()
    # One leader is far ahead. Four more are above a flat average. One liquid
    # name is below its own average and must not be bought.
    for i in range(16):
        stamp = f"{2006 + (i // 12):04d}-{(i % 12) + 1:02d}-01"
        rows.append((stamp, "LEADER", 10 + i * 5, 500_000))
        for name, level in (("A", 20), ("B", 30), ("C", 40), ("D", 50)):
            rows.append((stamp, name, level + i, 100_000))
        rows.append((stamp, "WEAK", 80 - i, 100_000))
    result = scan_sticky_leader(_panel(rows), {})
    assert result.gate_on
    assert [row.symbol for row in result.targets][0] == "LEADER"
    assert "WEAK" not in result.symbols
    assert len(result.targets) == 5
    assert abs(sum(row.weight for row in result.targets) - 1) < 1e-9


def test_a_holding_stays_when_it_slips_out_of_the_top_five():
    rows = _rising_market()
    for i in range(16):
        stamp = f"{2006 + (i // 12):04d}-{(i % 12) + 1:02d}-01"
        rows.append((stamp, "OLD", 30 + i, 200_000))
        for slot, name in enumerate(("N1", "N2", "N3", "N4", "N5")):
            rows.append((stamp, name, 20 + i * (3 + slot), 100_000))
    fresh = scan_sticky_leader(_panel(rows), {})
    carried = scan_sticky_leader(_panel(rows), {"OLD": 0.4})
    assert "OLD" not in fresh.symbols
    assert "OLD" in carried.symbols
    assert len(carried.targets) == 5


def test_the_shortlist_matches_the_scan_and_names_its_reason():
    rows = _rising_market()
    for i in range(16):
        stamp = f"{2006 + (i // 12):04d}-{(i % 12) + 1:02d}-01"
        rows.append((stamp, "OLD", 30 + i, 200_000))
        for slot, name in enumerate(("N1", "N2", "N3", "N4", "N5")):
            rows.append((stamp, name, 20 + i * (3 + slot), 100_000))
    panel = _panel(rows)
    universe, shortlist, explanation = sticky_leader_tables(panel, {"OLD": 1.0})
    result = scan_sticky_leader(panel, {"OLD": 1.0})
    assert list(shortlist["Symbol"]) == [row.symbol for row in result.targets]
    assert set(result.symbols) <= set(universe["Symbol"])
    assert len(universe) <= 200
    old = shortlist.loc[shortlist["Symbol"] == "OLD"].iloc[0]
    assert "already hold" in old["Why"]
    assert "10-month average" in old["Why"]
    fresh = shortlist.loc[shortlist["Symbol"] != "OLD"].iloc[0]
    assert "open slot" in fresh["Why"]
    assert "Monthly volatility" in universe.columns
    assert "Median volume" in universe.columns
    meets = universe["Screen"].str.startswith("Eligible")
    assert list(meets) == sorted(meets, reverse=True)
    assert universe.loc[meets, "Rank"].is_monotonic_decreasing


def test_gate_off_is_cash():
    rows = []
    for i in range(16):
        stamp = f"2007-{(i % 12) + 1:02d}-01" if i < 12 else f"2008-{(i - 11):02d}-01"
        rows.append((stamp, "NIFTYBEES", 200 - i * 5, 1_000_000))
        rows.append((stamp, "STILL", 20 + i, 100_000))
    result = scan_sticky_leader(_panel(rows), {"STILL": 1.0})
    assert not result.gate_on
    assert result.targets == ()


def test_november_2026_cash_book_matches_the_published_five():
    if not PANEL.is_file():
        return
    panel = pd.read_parquet(PANEL)
    panel["Date"] = pd.to_datetime(panel["Date"])
    panel = panel.loc[panel["Date"] <= "2026-11-01"]
    result = scan_sticky_leader(panel, {})
    weights = {row.symbol: row.weight for row in result.targets}
    assert result.gate_on
    assert list(weights) == ["CUPID", "AEROFLEX", "SBC", "LAURUSLABS", "RATNAVEER"]
    assert weights["CUPID"] == pytest_approx(0.4755)


def pytest_approx(value: float):
    import pytest

    return pytest.approx(value, abs=0.002)
