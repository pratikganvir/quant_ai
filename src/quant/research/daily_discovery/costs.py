"""CNC / delivery round-trip cost fraction of notional."""

from __future__ import annotations

from quant.research.explosive_research import transaction_cost

_CBO = {
    "costs": {
        "brokerage_bps": 0,
        "stt_bps": 0,
        "exchange_bps": 0.32,
        "stamp_bps": 0.3,
        "sebi_bps": 0.1,
        "gst_rate": 0.18,
        "slippage_bps": 0,
    }
}
_CSL = {
    "costs": {
        "brokerage_bps": 0,
        "stt_bps": 10.0,
        "exchange_bps": 0.32,
        "stamp_bps": 0,
        "sebi_bps": 0.1,
        "gst_rate": 0.18,
        "slippage_bps": 0,
    }
}


def cnc_round_trip_pct(notional: float, *, slip_bps: float = 5.0, flat_rs: float = 40.0) -> float:
    c = transaction_cost(notional, "BUY", _CBO) + transaction_cost(notional, "SELL", _CSL)
    c += flat_rs + notional * slip_bps / 10_000 * 2
    return c / notional