"""Turn a sticky-leader list into deposit, buy, and sell orders.

Stock targets are the sticky-leader scan. While the gate is on, those weights
sum to 1. While the gate is off, the account leaves stocks and sits in the deposit.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

from quant.research.sticky_leader_scan import RuleCheck, ScanExplanation, ScanResult, _wide, explain_sticky_leader

DEPOSIT = "Deposit"


@dataclass(frozen=True)
class ProposedOrder:
    symbol: str
    side: str
    weight: float | None
    rank: float | None
    close: float | None
    average: float | None
    suggested: float
    reason: str


@dataclass(frozen=True)
class FdDecision:
    result: ScanResult
    checks: tuple[RuleCheck, ...]
    orders: tuple[ProposedOrder, ...]
    equity: float


def decide_sticky_fd(
    panel: pd.DataFrame,
    positions: dict[str, float],
    cash: float,
    deposit: float,
) -> FdDecision:
    """Diff the live share book against this month's sticky-leader list."""
    close = _wide(panel, "Close")
    if close.empty:
        raise ValueError("The panel has no closes.")
    px = close.iloc[-1]
    held = {symbol: float(shares) for symbol, shares in positions.items() if shares > 0}
    marks: dict[str, float] = {}
    stock_value = 0.0
    for symbol, shares in held.items():
        price = px.get(symbol, np.nan) if symbol in px.index else np.nan
        if not np.isfinite(price) or float(price) <= 0:
            raise ValueError(f"No month-end close for {symbol}.")
        marks[symbol] = float(price)
        stock_value += shares * float(price)
    equity = float(cash) + float(deposit) + stock_value
    weights = {symbol: shares * marks[symbol] / equity for symbol, shares in held.items()} if equity > 0 else {}
    explanation = explain_sticky_leader(panel, weights)
    orders = _orders(explanation, held, marks, equity, float(deposit), float(cash) + stock_value)
    return FdDecision(explanation.result, explanation.checks, orders, equity)


def _orders(
    explanation: ScanExplanation,
    held: dict[str, float],
    marks: dict[str, float],
    equity: float,
    deposit: float,
    cash_after_sales: float,
) -> tuple[ProposedOrder, ...]:
    notes = {check.name: check.detail for check in explanation.checks if check.step == "holding"}
    if not explanation.result.gate_on:
        orders = [
            ProposedOrder(
                symbol=symbol,
                side="sell",
                weight=None,
                rank=None,
                close=marks[symbol],
                average=None,
                suggested=shares,
                reason=notes.get(symbol, "Gate is off. Sell at the next open."),
            )
            for symbol, shares in sorted(held.items())
        ]
        if cash_after_sales > 0:
            orders.append(
                ProposedOrder(
                    symbol=DEPOSIT,
                    side="deposit",
                    weight=None,
                    rank=None,
                    close=None,
                    average=None,
                    suggested=cash_after_sales,
                    reason="Leave the account in the deposit while the gate is off.",
                )
            )
        return tuple(orders)

    orders = []
    if deposit > 0:
        orders.append(
            ProposedOrder(
                symbol=DEPOSIT,
                side="close_deposit",
                weight=None,
                rank=None,
                close=None,
                average=None,
                suggested=deposit,
                reason="Close the deposit at the open and buy the list.",
            )
        )
    targets = {row.symbol: row for row in explanation.result.targets}
    for symbol in sorted(set(held) - set(targets)):
        orders.append(
            ProposedOrder(
                symbol=symbol,
                side="sell",
                weight=None,
                rank=None,
                close=marks[symbol],
                average=None,
                suggested=held[symbol],
                reason=notes.get(symbol, "The name is no longer on the list."),
            )
        )
    for row in explanation.result.targets:
        target_shares = math.floor(row.weight * equity / row.close) if row.close > 0 else 0
        current = held.get(row.symbol, 0.0)
        if row.symbol not in held:
            orders.append(
                ProposedOrder(
                    symbol=row.symbol,
                    side="buy",
                    weight=row.weight,
                    rank=row.rank,
                    close=row.close,
                    average=row.average,
                    suggested=float(target_shares),
                    reason="New name on the list.",
                )
            )
            continue
        gap = target_shares - current
        if gap > 0:
            orders.append(
                ProposedOrder(
                    symbol=row.symbol,
                    side="buy",
                    weight=row.weight,
                    rank=row.rank,
                    close=row.close,
                    average=row.average,
                    suggested=float(gap),
                    reason="Resize up to the target weight.",
                )
            )
        elif gap < 0:
            orders.append(
                ProposedOrder(
                    symbol=row.symbol,
                    side="sell",
                    weight=row.weight,
                    rank=row.rank,
                    close=row.close,
                    average=row.average,
                    suggested=float(-gap),
                    reason="Resize down to the target weight.",
                )
            )
    return tuple(orders)
