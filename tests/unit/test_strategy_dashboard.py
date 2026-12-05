"""Catalog grouping and dashboard pages over the research files already in the repo."""

from fastapi.testclient import TestClient

from quant.dashboard.app import create_app
from quant.dashboard.catalog import load_catalog, repo_root
from quant.dashboard.views import build_page, slice_page


def _by_id():
    return {strategy.id: strategy for strategy in load_catalog(repo_root())}


def test_sticky_fd_cash_links_rules_report_and_trades():
    strategy = _by_id()["average_only_sticky_fd_cash"]
    kinds = {doc.name: doc.kind for doc in strategy.documents}
    assert kinds["average_only_sticky_fd_cash_trade_rules.md"] == "rules"
    assert kinds["average_only_sticky_fd_cash.json"] == "data"
    assert kinds["average_only_sticky_fd_cash.md"] == "narrative"
    assert kinds["average_only_sticky_fd_cash_trades.xlsx"] == "trades"


def test_nifty_ce_reports_attach_to_the_itm_call_sell_strategy():
    strategy = _by_id()["nifty_itm_call_sell"]
    names = {doc.name for doc in strategy.documents}
    assert "nifty_itm_call_sell_trade_rules.md" in names
    assert "nifty_ce_2026_walkforward.json" in names
    assert "nifty_ce_2026_preregistered.json" in names
    assert "nifty_index_trend.json" not in names
    page = build_page(strategy)
    trade_columns = {column for table in page.trades for column in table.columns}
    assert "Signal" in trade_columns or "Signal date" in trade_columns
    assert sum(table.total for table in page.trades) > 0


def test_nifty_index_trend_aliases_to_the_10m_book():
    names = {doc.name for doc in _by_id()["nifty_10m_trend"].documents}
    assert "nifty_index_trend.json" in names
    assert "nifty_10m_trend_trade_rules.md" in names


def test_walk_forward_file_stays_with_the_top5_book():
    top5 = {doc.name for doc in _by_id()["average_only_top5"].documents}
    strength = {doc.name for doc in _by_id()["average_only_strength_weight"].documents}
    assert "average_only_walkforward_montecarlo.json" in top5
    assert "average_only_walkforward_montecarlo.json" not in strength
    assert "average_only_strength_weight_walkforward_montecarlo.json" in strength


def test_walk_forward_and_monte_carlo_land_in_the_view():
    page = build_page(_by_id()["average_only_top5"])
    tables = [table for report in page.reports for table in report.tables]
    walk = next(table for table in tables if table.title.startswith("Walk forward"))
    assert ["2006-2010", "Strategy", "39.0%"] == walk.rows[0][:3]
    monte_rows = [row for table in tables if table.title.startswith("Monte Carlo") for row in table.rows]
    assert any(row[1].endswith("×") for row in monte_rows)

    confirmed = build_page(_by_id()["average_only_confirmed_strength"])
    confirmed_tables = [table for report in confirmed.reports for table in report.tables]
    block = next(table for table in confirmed_tables if "Monte Carlo" in table.title)
    values = {row[0]: row[1] for row in block.rows}
    assert values["5th percentile"] == "61.29×"


def test_sticky_fd_portfolio_steps_month_by_month():
    page = build_page(_by_id()["average_only_sticky_fd_cash"])
    frames = {frame["date"]: frame for frame in page.portfolio[0]["frames"]}
    april = frames["2006-04-01"]
    assert [row["symbol"] for row in april["held"]] == ["BEML", "GFLLIMITED", "GREENPLY", "PRIMESECU", "RIIL"]
    assert april["sold"] == []
    assert april["account_text"] == "₹1,02,700.74"
    riil = next(row for row in april["held"] if row["symbol"] == "RIIL")
    assert riil["move"] == "-7.6%"
    assert riil["pnl"].startswith("-")
    assert april["realized_text"] == "+₹579.07"
    assert april["unrealized_text"] == "+₹2,121.67"
    assert round(sum(row["value"] for row in april["held"]), 2) == 102700.74
    assert round(sum(row["invested"] for row in april["held"]), 2) == 100579.07
    assert riil["invested_text"].startswith("₹")
    assert riil["value_text"].startswith("₹")
    deposit = frames["2026-05-01"]
    assert deposit["unrealized_text"] == "₹0.00"
    may = frames["2006-05-01"]
    assert may["sold"][0]["symbol"] == "RIIL"
    assert may["sold"][0]["result"] == "+37.9%"
    assert may["sold"][0]["invested_text"] == "₹22,255.80"
    assert may["sold"][0]["value_text"] == "₹30,697.39"
    assert "UNITECH" in [row["symbol"] for row in may["held"]]
    assert may["account_text"] == "₹1,27,109.07"
    assert [row["symbol"] for row in deposit["held"]] == ["Deposit"]
    assert page.portfolio[0]["frames"][-1]["account_text"] == "₹28,76,75,432.31"


def test_page_slice_covers_the_middle_of_a_long_list():
    rows = [[index] for index in range(120)]
    page, pages, sliced = slice_page(rows, page=2, size=50)
    assert (page, pages, sliced[0], sliced[-1]) == (2, 3, [50], [99])


def test_dashboard_serves_the_list_and_a_strategy_page():
    client = TestClient(create_app(repo_root()))
    home = client.get("/")
    assert home.status_code == 200
    assert "Gold futures" in home.text
    assert "Sticky leader with a deposit in cash" in home.text or "deposit" in home.text.lower()

    page = client.get("/strategies/average_only_sticky_fd_cash")
    assert page.status_code == 200
    assert "Walk forward" in page.text or "Windows" in page.text
    assert "Monte Carlo" in page.text
    assert "average_only_sticky_fd_cash_trades.xlsx" in page.text

    missing = client.get("/strategies/not-a-strategy")
    assert missing.status_code == 404
