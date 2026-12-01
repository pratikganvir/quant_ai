"""Option parquet inventory + read helpers."""

from __future__ import annotations

from datetime import date

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from quant.data.options_cache import (
    get_option_bars,
    list_option_coverage,
    list_option_underlyings,
    resolve_cached_option_symbol,
)
from quant.data.upstox import write_json_cache
from quant.data.upstox_options import (
    OptionContract,
    option_history_path,
    _serialize_contracts,
)


def _write_contract_map(cache, contract: OptionContract) -> None:
    path = cache / "instruments" / "nse_fo_opt_map.json.gz"
    write_json_cache(path, _serialize_contracts({contract.cache_symbol: contract}))


def test_option_cache_roundtrip(tmp_path):
    cache = tmp_path / "raw" / "upstox"
    contract = OptionContract(
        trading_symbol="RELIANCE24DEC2500CE",
        cache_symbol="RELIANCE24DEC2500CE",
        instrument_key="NSE_FO|111",
        underlying="RELIANCE",
        underlying_key="NSE_EQ|INE002A01018",
        expiry=date(2024, 12, 26),
        strike=2500.0,
        option_type="CE",
        lot_size=250,
        weekly=False,
        expired=False,
    )
    _write_contract_map(cache, contract)
    path = option_history_path(cache, contract.cache_symbol)
    path.parent.mkdir(parents=True, exist_ok=True)
    df = pd.DataFrame(
        [
            {
                "date": date(2024, 12, 2),
                "symbol": contract.cache_symbol,
                "open": 10.0,
                "high": 12.0,
                "low": 9.0,
                "close": 11.0,
                "volume": 100.0,
                "oi": 5000.0,
                "series": "OPT",
            },
            {
                "date": date(2024, 12, 3),
                "symbol": contract.cache_symbol,
                "open": 11.0,
                "high": 13.0,
                "low": 10.0,
                "close": 12.5,
                "volume": 110.0,
                "oi": 4800.0,
                "series": "OPT",
            },
        ]
    )
    pq.write_table(pa.Table.from_pandas(df, preserve_index=False), path)

    rows = list_option_coverage(cache_dir=cache, underlying="RELIANCE")
    assert len(rows) == 1
    assert rows[0].symbol == "RELIANCE24DEC2500CE"
    assert rows[0].n_bars == 2
    assert rows[0].option_type == "CE"
    assert rows[0].strike == 2500.0

    bars, meta = get_option_bars(
        "RELIANCE24DEC2500CE", date_start="2024-12-03", cache_dir=cache
    )
    assert len(bars) == 1
    assert bars[0]["close"] == 12.5
    assert bars[0]["oi"] == 4800.0
    assert meta is not None
    assert meta.underlying == "RELIANCE"

    und = list_option_underlyings(cache_dir=cache)
    assert und[0]["underlying"] == "RELIANCE"
    assert und[0]["n_cached"] == 1


def test_resolve_expired_trading_symbol(tmp_path):
    cache = tmp_path / "raw" / "upstox"
    contract = OptionContract(
        trading_symbol="NIFTY 20400 PE 17 APR 25",
        cache_symbol="NIFTY_20400_PE_17_APR_25",
        instrument_key="NSE_FO|47983|17-04-2025",
        underlying="NIFTY",
        underlying_key="NSE_INDEX|Nifty 50",
        expiry=date(2025, 4, 17),
        strike=20400.0,
        option_type="PE",
        lot_size=75,
        weekly=True,
        expired=True,
    )
    _write_contract_map(cache, contract)
    assert resolve_cached_option_symbol("NIFTY 20400 PE 17 APR 25", cache_dir=cache) == (
        "NIFTY_20400_PE_17_APR_25"
    )
