"""Live books, scanner runs, and the combined portfolio."""

from __future__ import annotations

from fastapi.testclient import TestClient

import pandas as pd

from quant.dashboard.app import create_app
from quant.dashboard.catalog import repo_root
from quant.dashboard.desk import Desk, DeskError
from quant.dashboard.store import SCANNER_ID


def _panel(rows: list[tuple[str, str, float, float]]) -> pd.DataFrame:
    frame = pd.DataFrame(rows, columns=["Date", "Symbol", "Close", "Volume"])
    frame["Date"] = pd.to_datetime(frame["Date"])
    return frame


def _rising(months: int = 16):
    rows = []
    for i in range(months):
        stamp = f"{2006 + (i // 12):04d}-{(i % 12) + 1:02d}-01"
        rows.append((stamp, "NIFTYBEES", 100 + i, 1_000_000))
        rows.append((stamp, "LEADER", 10 + i * 5, 500_000))
        for name, level in (("A", 20), ("B", 30), ("C", 40), ("D", 50)):
            rows.append((stamp, name, level + i, 100_000))
    return _panel(rows)


def _falling(months: int = 16):
    rows = []
    for i in range(months):
        year = 2007 + (i // 12)
        month = (i % 12) + 1
        rows.append((f"{year:04d}-{month:02d}-01", "NIFTYBEES", 200 - i * 5, 1_000_000))
        rows.append((f"{year:04d}-{month:02d}-01", "STILL", 40 + i, 100_000))
    return _panel(rows)


def test_a_recorded_buy_cuts_cash_and_a_skip_does_not(tmp_path):
    desk = Desk(tmp_path / "desk.sqlite")
    desk.join("average_only_sticky_fd_cash", 100_000)
    desk.set_enabled(SCANNER_ID, True)
    run_id = desk.run_scanner(SCANNER_ID, _rising())
    run = desk.run(run_id)
    buys = [order for order in run.orders if order.side == "buy"]
    assert buys
    first, second = buys[0], buys[1]
    desk.record_fill(first.id, 1, 85, "2007-05-02")
    desk.skip_order(second.id)
    book = desk.portfolio({})
    sleeve = book.sleeves[0]
    assert sleeve.cash == 100_000 - 85
    held = {position.symbol: position.shares for position in sleeve.positions}
    assert held == {first.symbol: 1}
    again = {order.id: order.status for order in desk.run(run_id).orders}
    assert again[first.id] == "done"
    assert again[second.id] == "skipped"


def test_two_joined_strategies_add_into_one_equity(tmp_path):
    desk = Desk(tmp_path / "desk.sqlite")
    desk.join("average_only_sticky_fd_cash", 100_000)
    desk.join("average_only_top5", 50_000)
    view = desk.portfolio({}, {"average_only_sticky_fd_cash": "FD cash", "average_only_top5": "Top 5"})
    assert view.cash == 150_000
    assert view.deposit == 0
    assert view.equity == 150_000
    assert {sleeve.title for sleeve in view.sleeves} == {"FD cash", "Top 5"}


def test_a_run_is_refused_while_the_scanner_is_off(tmp_path):
    desk = Desk(tmp_path / "desk.sqlite")
    desk.join("average_only_sticky_fd_cash", 100_000)
    try:
        desk.run_scanner(SCANNER_ID, _rising())
    except DeskError as exc:
        assert "off" in str(exc)
    else:
        raise AssertionError("expected the scanner to refuse the run")


def test_the_next_cash_month_credits_deposit_interest_once(tmp_path):
    desk = Desk(tmp_path / "desk.sqlite")
    desk.join("average_only_sticky_fd_cash", 120_000)
    desk.set_enabled(SCANNER_ID, True)
    first = desk.run(desk.run_scanner(SCANNER_ID, _falling()))
    assert first.interest == 0
    deposit = next(order for order in first.orders if order.side == "deposit")
    desk.record_fill(deposit.id, 120_000, None, "2008-05-02")
    second = desk.run(desk.run_scanner(SCANNER_ID, _falling(17)))
    assert second.interest == 700
    third = desk.run(desk.run_scanner(SCANNER_ID, _falling(17)))
    assert third.interest == 0
    view = desk.portfolio({})
    assert view.deposit == 120_700


def test_desk_pages_return_200(tmp_path):
    app = create_app(repo_root(), desk_path=tmp_path / "desk.sqlite")
    client = TestClient(app, follow_redirects=False)
    assert client.get("/scanners").status_code == 200
    assert client.get("/scanners/sticky_fd_cash").status_code == 200
    assert client.get("/portfolio").status_code == 200
    page = client.get("/strategies/average_only_sticky_fd_cash")
    assert page.status_code == 200
    assert 'href="/scanners/sticky_fd_cash"' in page.text
    joined = client.post("/portfolio/join", data={"strategy_id": "average_only_top5", "cash": "25000"})
    assert joined.status_code == 303
    book = client.get("/portfolio")
    assert "₹25,000.00" in book.text
