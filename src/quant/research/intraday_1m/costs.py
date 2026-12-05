"""India MIS round-trip cost as fraction of notional."""

from __future__ import annotations

from quant.research.explosive_research import transaction_cost

DEFAULT_COST_CFG_BUY = {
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
DEFAULT_COST_CFG_SELL = {
    "costs": {
        "brokerage_bps": 0,
        "stt_bps": 2.5,
        "exchange_bps": 0.32,
        "stamp_bps": 0,
        "sebi_bps": 0.1,
        "gst_rate": 0.18,
        "slippage_bps": 0,
    }
}


def round_trip_cost_pct(notional: float, *, slip_bps: float = 3.0, flat_rs: float = 40.0) -> float:
    """Total cost in rupees / notional → decimal."""
    c = transaction_cost(notional, "BUY", DEFAULT_COST_CFG_BUY)
    c += transaction_cost(notional, "SELL", DEFAULT_COST_CFG_SELL)
    c += flat_rs + notional * slip_bps / 10_000 * 2
    return c / notional