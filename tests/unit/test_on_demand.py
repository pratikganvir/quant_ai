"""On-demand Upstox sync used when MCP reads miss the local cache."""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd

from quant.data.on_demand import (
    cache_covers_request,
    ensure_market_data,
    looks_like_option,
    normalize_period,
)


def test_normalize_period_aliases():
    assert normalize_period("daily") == "day"
    assert normalize_period("1m") == "1minute"
    assert normalize_period("monthly") == "month"
    assert normalize_period(None) == "day"


def test_option_symbol_detection():
    assert looks_like_option("RELIANCE24DEC2500CE")
    assert looks_like_option("NIFTY25000PE")
    assert not looks_like_option("RELIANCE")
    assert not looks_like_option("NIFTY")


def test_cache_covers_request_only_without_bounds(tmp_path):
    path = tmp_path / "RELIANCE.parquet"
    assert cache_covers_request(path, None, None) is False
    path.write_bytes(b"x")
    assert cache_covers_request(path, None, None) is True
    assert cache_covers_request(path, "2024-01-01", None) is False


def test_long_minute_range_is_not_rejected():
    calls: list[dict] = []

    class Fake:
        def sync_symbol(self, symbol, start, end, **kwargs):
            calls.append({"symbol": symbol, "start": start, "end": end, **kwargs})
            return {
                "symbol": symbol,
                "status": "partial",
                "rows": 1,
                "api_calls": 1,
                "interval": "1minute",
                "partial": True,
                "pending_from": "2020-05-01",
                "pending_to": "2024-01-01",
            }

    out = ensure_market_data(
        symbol="RELIANCE",
        period="1minute",
        date_start="2020-01-01",
        date_end="2024-01-01",
        client=Fake(),
    )
    assert out["status"] == "partial"
    assert out["pending_from"] == "2020-05-01"
    assert calls[0]["start"] == date(2020, 1, 1)
    assert calls[0]["end"] == date(2024, 1, 1)
    assert calls[0]["max_missing_days"] == 120


def test_equity_sync_uses_requested_window():
    calls: list[tuple] = []

    class Fake:
        def sync_symbol(self, symbol, start, end, **kwargs):
            calls.append((symbol, start, end, kwargs.get("interval"), kwargs.get("instrument_key")))
            return {
                "symbol": symbol,
                "status": "cached",
                "rows": 4,
                "api_calls": 0,
                "interval": kwargs.get("interval"),
            }

    out = ensure_market_data(
        symbol="reliance",
        period="week",
        date_start="2024-01-01",
        date_end="2024-03-01",
        client=Fake(),
    )
    assert out["status"] == "cached"
    assert out["instrument"] == "equity"
    assert out["period"] == "week"
    assert calls == [("RELIANCE", date(2024, 1, 1), date(2024, 3, 1), "week", None)]


def test_index_uses_instrument_key(tmp_path):
    calls: list[tuple] = []

    class Fake:
        cache_dir = tmp_path

        def sync_symbol(self, symbol, start, end, **kwargs):
            calls.append((symbol, kwargs.get("instrument_key"), kwargs.get("history_path")))
            return {"symbol": symbol, "status": "updated", "rows": 2, "api_calls": 1, "interval": "day"}

    out = ensure_market_data(
        symbol="NIFTY",
        period="day",
        date_start="2024-01-02",
        date_end="2024-01-05",
        client=Fake(),
    )
    assert out["instrument"] == "index"
    assert out["instrument_key"] == "NSE_INDEX|Nifty 50"
    assert calls[0][0] == "NIFTY"
    assert calls[0][1] == "NSE_INDEX|Nifty 50"
    assert calls[0][2] == tmp_path / "symbols" / "nse_index" / "NIFTY.parquet"


def test_raw_instrument_key(tmp_path):
    calls: list[str] = []

    class Fake:
        cache_dir = tmp_path

        def sync_symbol(self, symbol, start, end, **kwargs):
            calls.append(kwargs["instrument_key"])
            return {"symbol": symbol, "status": "cached", "rows": 1, "api_calls": 0, "interval": "day"}

    out = ensure_market_data(
        instrument_key="NSE_FO|12345",
        period="day",
        date_start="2024-01-02",
        date_end="2024-01-05",
        client=Fake(),
    )
    assert out["instrument"] == "instrument"
    assert calls == ["NSE_FO|12345"]
    assert out["symbol"] == "NSE_FO_12345"


def test_option_symbol_delegates(monkeypatch):
    seen: dict[str, object] = {}

    def resolve(client, symbol):
        seen["symbol"] = symbol
        return ["contract"]

    def sync_contract(client, contract, start, end, **kwargs):
        seen["contract"] = contract
        seen["interval"] = kwargs["interval"]
        return {"symbol": "RELIANCE24DEC2500CE", "status": "cached", "rows": 8, "api_calls": 0}

    monkeypatch.setattr("quant.data.on_demand._resolve_option", resolve)
    monkeypatch.setattr("quant.data.on_demand.sync_option_contract", sync_contract)
    out = ensure_market_data(
        symbol="RELIANCE24DEC2500CE",
        date_start="2024-12-01",
        date_end="2024-12-20",
        client=object(),
    )
    assert out["instrument"] == "option"
    assert out["status"] == "cached"
    assert seen["contract"] == "contract"
    assert seen["interval"] == "day"


def test_include_bars_reads_parquet(tmp_path):
    path = tmp_path / "symbols" / "nse" / "RELIANCE.parquet"
    path.parent.mkdir(parents=True)
    pd.DataFrame(
        [
            {
                "date": date(2024, 1, 2),
                "symbol": "RELIANCE",
                "open": 1.0,
                "high": 2.0,
                "low": 0.5,
                "close": 1.5,
                "volume": 10.0,
            },
            {
                "date": date(2024, 1, 3),
                "symbol": "RELIANCE",
                "open": 1.5,
                "high": 2.5,
                "low": 1.0,
                "close": 2.0,
                "volume": 12.0,
            },
        ]
    ).to_parquet(path)

    class Fake:
        def sync_symbol(self, symbol, start, end, **kwargs):
            return {
                "symbol": symbol,
                "status": "cached",
                "rows": 2,
                "api_calls": 0,
                "interval": "day",
                "path": str(path),
            }

    out = ensure_market_data(
        symbol="RELIANCE",
        period="day",
        date_start="2024-01-01",
        date_end="2024-01-31",
        include_bars=True,
        limit=1,
        client=Fake(),
    )
    assert out["count"] == 1
    assert out["bars"][0]["date"] == "2024-01-03"
    assert out["bars"][0]["close"] == 2.0


def test_default_day_window_is_one_year():
    today = date(2024, 6, 1)
    seen: dict[str, date] = {}

    class Fake:
        def sync_symbol(self, symbol, start, end, **kwargs):
            seen["start"] = start
            seen["end"] = end
            return {"symbol": symbol, "status": "cached", "rows": 0, "api_calls": 0, "interval": "day"}

    ensure_market_data(symbol="RELIANCE", period="day", client=Fake(), today=today)
    assert seen["end"] == today
    assert seen["start"] == today - timedelta(days=365)
