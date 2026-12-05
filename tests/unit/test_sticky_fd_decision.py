"""Sticky-leader FD decisions stay on the same list as the scan."""

from __future__ import annotations

import pandas as pd

from quant.research.sticky_fd_decision import decide_sticky_fd
from quant.research.sticky_leader_scan import explain_sticky_leader, scan_sticky_leader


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


def test_explanation_targets_match_the_scan():
    rows = _rising_market()
    for i in range(16):
        stamp = f"{2006 + (i // 12):04d}-{(i % 12) + 1:02d}-01"
        rows.append((stamp, "OLD", 30 + i, 200_000))
        for slot, name in enumerate(("N1", "N2", "N3", "N4", "N5")):
            rows.append((stamp, name, 20 + i * (3 + slot), 100_000))
    panel = _panel(rows)
    explanation = explain_sticky_leader(panel, {"OLD": 0.4})
    result = scan_sticky_leader(panel, {"OLD": 0.4})
    assert explanation.result.targets == result.targets
    assert "OLD" in explanation.result.symbols
    kept = next(check for check in explanation.checks if check.step == "holding" and check.name == "OLD")
    assert kept.passed


def test_a_holding_below_its_average_is_a_failed_check():
    rows = _rising_market()
    for i in range(16):
        stamp = f"{2006 + (i // 12):04d}-{(i % 12) + 1:02d}-01"
        rows.append((stamp, "LEADER", 10 + i * 5, 500_000))
        for name, level in (("A", 20), ("B", 30), ("C", 40), ("D", 50)):
            rows.append((stamp, name, level + i, 100_000))
        rows.append((stamp, "WEAK", 80 - i, 100_000))
    panel = _panel(rows)
    explanation = explain_sticky_leader(panel, {"WEAK": 1.0})
    note = next(check for check in explanation.checks if check.name == "WEAK")
    assert not note.passed
    assert "10-month" in note.detail
    assert "WEAK" not in explanation.result.symbols


def test_gate_off_sells_stocks_and_opens_the_deposit():
    rows = []
    for i in range(16):
        stamp = f"2007-{(i % 12) + 1:02d}-01" if i < 12 else f"2008-{(i - 11):02d}-01"
        rows.append((stamp, "NIFTYBEES", 200 - i * 5, 1_000_000))
        rows.append((stamp, "STILL", 20 + i, 100_000))
    panel = _panel(rows)
    decision = decide_sticky_fd(panel, {"STILL": 10}, cash=0, deposit=0)
    assert not decision.result.gate_on
    assert decision.result.targets == ()
    sells = [order for order in decision.orders if order.side == "sell"]
    deposits = [order for order in decision.orders if order.side == "deposit"]
    assert [order.symbol for order in sells] == ["STILL"]
    assert sells[0].suggested == 10
    assert len(deposits) == 1
    assert deposits[0].suggested == decision.equity
    assert decision.equity == 10 * sells[0].close
