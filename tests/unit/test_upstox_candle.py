"""Upstox v2 and v3 candle URLs, and sync that does not refetch cached days."""

from __future__ import annotations

from datetime import date

import pandas as pd

from quant.data.on_demand import ensure_market_data, normalize_period
from quant.data.upstox import (
    UpstoxClient,
    historical_candle_url,
    parse_candle_period,
    symbol_history_path,
)


def test_legacy_periods_stay_on_v2_and_v3_covers_the_rest():
    assert parse_candle_period("1minute").api_version == "v2"
    assert parse_candle_period("30m").api_version == "v2"
    assert parse_candle_period("daily").api_version == "v2"
    assert parse_candle_period("week").api_version == "v2"
    assert parse_candle_period("monthly").api_version == "v2"

    fifteen = parse_candle_period("15m")
    assert fifteen.api_version == "v3"
    assert fifteen.key == "15minute"
    assert (fifteen.v3_unit, fifteen.v3_interval) == ("minutes", 15)
    assert fifteen.same_calendar_month is True

    hour = parse_candle_period("4hour")
    assert hour.api_version == "v3"
    assert hour.key == "4hour"
    assert (hour.v3_unit, hour.v3_interval) == ("hours", 4)
    assert hour.same_calendar_month is False

    forced = parse_candle_period("day", api_version="v3")
    assert forced.api_version == "v3"
    assert forced.key == "day"
    assert (forced.v3_unit, forced.v3_interval) == ("days", 1)
    assert normalize_period("minutes/15") == "15minute"


def test_historical_urls_for_v2_and_v3():
    v2 = historical_candle_url(
        "NSE_EQ|INE002A01018",
        parse_candle_period("day"),
        date(2024, 1, 31),
        date(2024, 1, 1),
    )
    assert v2 == (
        "https://api.upstox.com/v2/historical-candle/"
        "NSE_EQ%7CINE002A01018/day/2024-01-31/2024-01-01"
    )
    v3 = historical_candle_url(
        "NSE_EQ|INE002A01018",
        parse_candle_period("15minute"),
        date(2024, 1, 31),
        date(2024, 1, 1),
    )
    assert v3 == (
        "https://api.upstox.com/v3/historical-candle/"
        "NSE_EQ%7CINE002A01018/minutes/15/2024-01-31/2024-01-01"
    )


def _write_days(path, days: list[date]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(
        [
            {
                "date": day,
                "symbol": "RELIANCE",
                "open": 1.0,
                "high": 1.0,
                "low": 1.0,
                "close": 1.0,
                "volume": 1.0,
            }
            for day in days
        ]
    ).to_parquet(path)


def test_sync_skips_network_when_parquet_covers_the_window(tmp_path):
    path = symbol_history_path(tmp_path, "RELIANCE", interval="day")
    _write_days(path, [date(2024, 1, 2), date(2024, 1, 3), date(2024, 1, 4)])
    client = UpstoxClient(access_token="token", cache_dir=tmp_path, use_cache=True)

    def _boom(*_args, **_kwargs):
        raise AssertionError("network should not be used")

    client.load_nse_eq_map = _boom  # type: ignore[method-assign]
    client.fetch_candles = _boom  # type: ignore[method-assign]
    result = client.sync_symbol("RELIANCE", date(2024, 1, 2), date(2024, 1, 4), interval="day")
    assert result["status"] == "cached"
    assert result["api_calls"] == 0
    assert result["api_version"] == "v2"


def test_sync_requests_only_the_missing_day(tmp_path):
    path = symbol_history_path(tmp_path, "RELIANCE", interval="day")
    _write_days(path, [date(2024, 1, 2), date(2024, 1, 4)])
    client = UpstoxClient(access_token="token", cache_dir=tmp_path, use_cache=True)
    calls: list[tuple[date, date, str]] = []

    def fetch(instrument_key, from_d, to_d, **kwargs):
        calls.append((from_d, to_d, kwargs.get("api_version")))
        return [["2024-01-03T00:00:00+05:30", 1, 1, 1, 1, 1]]

    client.load_nse_eq_map = lambda **_kwargs: {"RELIANCE": "NSE_EQ|INE"}  # type: ignore[method-assign]
    client.fetch_candles = fetch  # type: ignore[method-assign]
    result = client.sync_symbol("RELIANCE", date(2024, 1, 2), date(2024, 1, 4), interval="day")
    assert calls == [(date(2024, 1, 3), date(2024, 1, 3), "v2")]
    assert result["status"] == "updated"
    assert result["api_calls"] == 1


def test_ensure_v3_period_does_not_refetch_cached_rows(tmp_path):
    client = UpstoxClient(access_token="token", cache_dir=tmp_path, use_cache=True)
    path = symbol_history_path(tmp_path, "RELIANCE", interval="15minute")
    _write_days(path, [date(2024, 1, 2), date(2024, 1, 3)])

    def _boom(*_args, **_kwargs):
        raise AssertionError("cached 15-minute window should not be fetched")

    client.load_nse_eq_map = _boom  # type: ignore[method-assign]
    client.fetch_candles = _boom  # type: ignore[method-assign]
    out = ensure_market_data(
        symbol="RELIANCE",
        period="15minute",
        date_start="2024-01-02",
        date_end="2024-01-03",
        client=client,
    )
    assert out["status"] == "cached"
    assert out["api_calls"] == 0
    assert out["api_version"] == "v3"


def _saved_dates(path) -> set[date]:
    frame = pd.read_parquet(path)
    return set(pd.to_datetime(frame["date"]).dt.date)


def test_date_range_fetches_only_missing_dates_and_keeps_the_rest(tmp_path):
    path = symbol_history_path(tmp_path, "RELIANCE", interval="day")
    _write_days(
        path,
        [date(2023, 12, 15), date(2024, 1, 2), date(2024, 1, 4), date(2024, 2, 1)],
    )
    client = UpstoxClient(access_token="token", cache_dir=tmp_path, use_cache=True)
    calls: list[tuple[date, date]] = []

    def fetch(_instrument_key, from_d, to_d, **_kwargs):
        calls.append((from_d, to_d))
        rows = []
        day = from_d
        while day <= to_d:
            if day.weekday() < 5:
                rows.append([f"{day.isoformat()}T00:00:00+05:30", 1, 1, 1, 1, 1])
            day = day.fromordinal(day.toordinal() + 1)
        return rows

    client.load_nse_eq_map = lambda **_kwargs: {"RELIANCE": "NSE_EQ|INE"}  # type: ignore[method-assign]
    client.fetch_candles = fetch  # type: ignore[method-assign]
    result = client.sync_symbol("RELIANCE", date(2024, 1, 2), date(2024, 1, 10), interval="day")
    assert calls == [
        (date(2024, 1, 3), date(2024, 1, 3)),
        (date(2024, 1, 5), date(2024, 1, 5)),
        (date(2024, 1, 8), date(2024, 1, 10)),
    ]
    assert result["status"] == "updated"
    saved = _saved_dates(path)
    assert {date(2023, 12, 15), date(2024, 1, 2), date(2024, 1, 4), date(2024, 2, 1)} <= saved
    assert date(2024, 1, 3) in saved
    assert date(2024, 1, 10) in saved


def test_refresh_of_a_subrange_keeps_bars_outside_it(tmp_path):
    path = symbol_history_path(tmp_path, "RELIANCE", interval="day")
    _write_days(path, [date(2024, 1, 2), date(2024, 6, 3)])
    client = UpstoxClient(access_token="token", cache_dir=tmp_path, use_cache=True)
    calls: list[tuple[date, date]] = []

    def fetch(_instrument_key, from_d, to_d, **_kwargs):
        calls.append((from_d, to_d))
        return [[f"{from_d.isoformat()}T00:00:00+05:30", 9, 9, 9, 9, 9]]

    client.load_nse_eq_map = lambda **_kwargs: {"RELIANCE": "NSE_EQ|INE"}  # type: ignore[method-assign]
    client.fetch_candles = fetch  # type: ignore[method-assign]
    client.sync_symbol(
        "RELIANCE",
        date(2024, 1, 2),
        date(2024, 1, 2),
        interval="day",
        refresh_cache=True,
    )
    assert calls == [(date(2024, 1, 2), date(2024, 1, 2))]
    saved = pd.read_parquet(path)
    by_day = {pd.Timestamp(row.date).date(): row.close for row in saved.itertuples()}
    assert by_day[date(2024, 1, 2)] == 9.0
    assert by_day[date(2024, 6, 3)] == 1.0


def _write_minutes(path, days: list[date]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(
        [
            {
                "datetime": pd.Timestamp(day) + pd.Timedelta(hours=9, minutes=15),
                "date": day,
                "symbol": "RELIANCE",
                "open": 1.0,
                "high": 1.0,
                "low": 1.0,
                "close": 1.0,
                "volume": 1.0,
            }
            for day in days
        ]
    ).to_parquet(path)


def test_long_minute_range_fills_only_the_hole_and_returns_cached_bars(tmp_path):
    path = symbol_history_path(tmp_path, "RELIANCE", interval="1minute")
    days = [stamp.date() for stamp in pd.bdate_range("2020-01-01", "2020-06-01")]
    hole = date(2020, 3, 4)
    outside = date(2019, 12, 31)
    _write_minutes(path, [outside, *[day for day in days if day != hole]])
    client = UpstoxClient(access_token="token", cache_dir=tmp_path, use_cache=True)
    calls: list[tuple[date, date]] = []

    def fetch(_instrument_key, from_d, to_d, **_kwargs):
        calls.append((from_d, to_d))
        return [[f"{from_d.isoformat()}T09:15:00+05:30", 1, 1, 1, 1, 1]]

    client.load_nse_eq_map = lambda **_kwargs: {"RELIANCE": "NSE_EQ|INE"}  # type: ignore[method-assign]
    client.fetch_candles = fetch  # type: ignore[method-assign]
    out = ensure_market_data(
        symbol="RELIANCE",
        period="1minute",
        date_start="2020-01-01",
        date_end="2020-06-01",
        include_bars=True,
        client=client,
    )
    assert calls == [(hole, hole)]
    assert out["status"] == "updated"
    assert out["api_calls"] == 1
    returned = {bar["date"] for bar in out["bars"]}
    assert "2020-01-02" in returned
    assert "2020-03-04" in returned
    assert "2019-12-31" not in returned
    assert outside in _saved_dates(path)
    assert hole in _saved_dates(path)


def test_empty_long_minute_range_fetches_a_budget_and_reports_the_rest(tmp_path):
    client = UpstoxClient(access_token="token", cache_dir=tmp_path, use_cache=True)
    calls: list[tuple[date, date]] = []

    def fetch(_instrument_key, from_d, to_d, **_kwargs):
        calls.append((from_d, to_d))
        return [[f"{from_d.isoformat()}T09:15:00+05:30", 1, 1, 1, 1, 1]]

    client.load_nse_eq_map = lambda **_kwargs: {"RELIANCE": "NSE_EQ|INE"}  # type: ignore[method-assign]
    client.fetch_candles = fetch  # type: ignore[method-assign]
    result = client.sync_symbol(
        "RELIANCE",
        date(2020, 1, 1),
        date(2024, 1, 1),
        interval="1minute",
        max_missing_days=120,
    )
    spanned = sum((end - start).days + 1 for start, end in calls)
    assert spanned <= 120
    assert calls[0][0] == date(2020, 1, 1)
    assert result["status"] == "partial"
    assert result["pending_from"] == (calls[-1][1].fromordinal(calls[-1][1].toordinal() + 1)).isoformat()
    assert result["pending_to"] == "2024-01-01"
