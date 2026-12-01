"""NSE F&O option instrument helpers and candle conversion."""

from __future__ import annotations

from dataclasses import replace
from datetime import date

import pytest

import pandas as pd

from quant.data.upstox import UpstoxClient, write_json_cache
from quant.data.upstox_options import (
    OptionContract,
    candles_to_option_dataframe,
    clip_contract_window,
    contract_from_raw,
    filter_contracts,
    option_cache_symbol,
    option_candle_url,
    option_history_path,
    parse_expiry,
    read_live_option_map,
    sync_option_contract,
    _serialize_contracts,
)


def test_option_cache_symbol_strips_spaces():
    assert option_cache_symbol("NIFTY 20400 PE 17 APR 25") == "NIFTY_20400_PE_17_APR_25"
    assert option_cache_symbol("RELIANCE24DEC2500CE") == "RELIANCE24DEC2500CE"


def test_parse_expiry_iso_and_epoch():
    assert parse_expiry("2025-04-17") == date(2025, 4, 17)
    # 2024-12-24 00:00 IST
    assert parse_expiry(1734978600000) == date(2024, 12, 24)


def test_option_candle_url_live_vs_expired():
    live = option_candle_url(
        "NSE_FO|12345", "day", date(2025, 1, 31), date(2025, 1, 1), expired=False
    )
    expired = option_candle_url(
        "NSE_FO|12345|31-01-2025", "day", date(2025, 1, 31), date(2025, 1, 1), expired=True
    )
    assert "/historical-candle/" in live
    assert "/expired-instruments/historical-candle/" in expired
    assert "NSE_FO%7C12345" in live
    assert "31-01-2025" in expired


def test_candles_to_option_dataframe_includes_oi():
    candles = [
        ["2024-12-03T00:00:00+05:30", 10.0, 12.0, 9.0, 11.0, 1000, 5000],
        ["2024-12-04T00:00:00+05:30", 11.0, 13.0, 10.0, 12.5, 1100, 4800],
    ]
    df = candles_to_option_dataframe(candles, "RELIANCE24DEC2500CE")
    assert len(df) == 2
    assert df["symbol"].iloc[0] == "RELIANCE24DEC2500CE"
    assert df["oi"].iloc[0] == 5000.0
    assert df["date"].iloc[1] == date(2024, 12, 4)


def test_candles_to_option_dataframe_intraday():
    candles = [
        ["2024-12-03T09:15:00+05:30", 10.0, 12.0, 9.0, 11.0, 100, 5000],
        ["2024-12-03T09:16:00+05:30", 11.0, 13.0, 10.0, 12.5, 110, 4990],
    ]
    df = candles_to_option_dataframe(candles, "NIFTY24DEC24000CE", interval="1minute")
    assert "datetime" in df.columns
    assert df["datetime"].iloc[1] > df["datetime"].iloc[0]


def test_contract_from_raw_live_and_expired():
    live = contract_from_raw(
        {
            "segment": "NSE_FO",
            "trading_symbol": "RELIANCE24DEC2500CE",
            "instrument_key": "NSE_FO|111",
            "instrument_type": "CE",
            "expiry": "2024-12-26",
            "strike_price": 2500,
            "lot_size": 250,
            "underlying_symbol": "RELIANCE",
            "underlying_key": "NSE_EQ|INE002A01018",
            "weekly": False,
        },
        expired=False,
    )
    assert live is not None
    assert live.cache_symbol == "RELIANCE24DEC2500CE"
    assert live.option_type == "CE"
    assert live.expired is False

    expired = contract_from_raw(
        {
            "trading_symbol": "NIFTY 20400 PE 17 APR 25",
            "instrument_key": "NSE_FO|47983|17-04-2025",
            "instrument_type": "PE",
            "expiry": "2025-04-17",
            "strike_price": 20400,
            "lot_size": 75,
            "underlying_symbol": "NIFTY",
            "underlying_key": "NSE_INDEX|Nifty 50",
            "weekly": True,
        },
        expired=True,
    )
    assert expired is not None
    assert expired.cache_symbol == "NIFTY_20400_PE_17_APR_25"
    assert expired.expired is True
    assert expired.weekly is True


def test_filter_and_clip_contracts():
    c1 = OptionContract(
        trading_symbol="RELIANCE24DEC2500CE",
        cache_symbol="RELIANCE24DEC2500CE",
        instrument_key="NSE_FO|1",
        underlying="RELIANCE",
        underlying_key="NSE_EQ|X",
        expiry=date(2024, 12, 26),
        strike=2500.0,
        option_type="CE",
        lot_size=250,
        weekly=False,
        expired=False,
    )
    c2 = replace(
        c1,
        trading_symbol="RELIANCE24DEC2600PE",
        cache_symbol="RELIANCE24DEC2600PE",
        option_type="PE",
        strike=2600.0,
    )
    rows = filter_contracts([c1, c2], option_type="CE", strike_min=2400, strike_max=2550)
    assert [r.cache_symbol for r in rows] == ["RELIANCE24DEC2500CE"]

    window = clip_contract_window(c1, date(2024, 1, 1), date(2025, 1, 1))
    assert window is not None
    assert window[1] == date(2024, 12, 26)
    assert clip_contract_window(c1, date(2025, 1, 1), date(2025, 2, 1)) is None


def test_filter_rejects_bad_option_type():
    with pytest.raises(ValueError, match="CE or PE"):
        filter_contracts([], option_type="FUT")


def test_live_option_map_roundtrip(tmp_path):
    c = OptionContract(
        trading_symbol="NIFTY24DEC24000CE",
        cache_symbol="NIFTY24DEC24000CE",
        instrument_key="NSE_FO|9",
        underlying="NIFTY",
        underlying_key="NSE_INDEX|Nifty 50",
        expiry=date(2024, 12, 26),
        strike=24000.0,
        option_type="CE",
        lot_size=75,
        weekly=False,
        expired=False,
    )
    path = tmp_path / "instruments" / "nse_fo_opt_map.json.gz"
    write_json_cache(path, _serialize_contracts({c.cache_symbol: c}))
    loaded = read_live_option_map(tmp_path)
    assert loaded[c.cache_symbol].strike == 24000.0
    assert loaded[c.cache_symbol].expiry == date(2024, 12, 26)


def test_option_history_path_uses_fo_subdir(tmp_path):
    path = option_history_path(tmp_path, "NIFTY 20400 PE 17 APR 25")
    assert path.parent.name == "nse_fo_opt"
    assert path.name == "NIFTY_20400_PE_17_APR_25.parquet"
    minute = option_history_path(tmp_path, "RELIANCE24DEC2500CE", interval="1minute")
    assert minute.parent.name == "nse_fo_opt_1minute"


def test_option_date_range_fetches_the_gap_and_keeps_other_days(tmp_path, monkeypatch):
    contract = OptionContract(
        trading_symbol="RELIANCE24DEC2500CE",
        cache_symbol="RELIANCE24DEC2500CE",
        instrument_key="NSE_FO|1",
        underlying="RELIANCE",
        underlying_key="NSE_EQ|X",
        expiry=date(2024, 12, 26),
        strike=2500.0,
        option_type="CE",
        lot_size=250,
        weekly=False,
        expired=False,
    )
    path = option_history_path(tmp_path, contract.cache_symbol)
    path.parent.mkdir(parents=True)
    pd.DataFrame(
        [
            {
                "date": day,
                "symbol": contract.cache_symbol,
                "open": 1.0,
                "high": 1.0,
                "low": 1.0,
                "close": 1.0,
                "volume": 1.0,
                "oi": 1.0,
                "series": "OPT",
            }
            for day in (date(2024, 1, 2), date(2024, 6, 3))
        ]
    ).to_parquet(path)
    calls: list[tuple[date, date]] = []

    def fetch(_client, _key, from_d, to_d, **_kwargs):
        calls.append((from_d, to_d))
        return [[f"{from_d.isoformat()}T00:00:00+05:30", 1, 1, 1, 1, 1, 0]]

    monkeypatch.setattr("quant.data.upstox_options.fetch_option_candles", fetch)
    client = UpstoxClient(access_token="token", cache_dir=tmp_path, use_cache=True)
    result = sync_option_contract(client, contract, date(2024, 1, 2), date(2024, 1, 3))
    assert calls == [(date(2024, 1, 3), date(2024, 1, 3))]
    assert result["status"] == "updated"
    saved = pd.read_parquet(path)
    saved_days = set(pd.to_datetime(saved["date"]).dt.date)
    assert saved_days == {date(2024, 1, 2), date(2024, 1, 3), date(2024, 6, 3)}
