"""Sticky-leader month-end list.

The signal uses only data through the month that just closed. The next open
is not required. A name is bought at that open if the open is a positive price.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import numpy as np
import pandas as pd

SIDE_NAMES = 5


@dataclass(frozen=True)
class TargetName:
    symbol: str
    weight: float
    rank: float
    close: float
    average: float


@dataclass(frozen=True)
class ScanResult:
    signal_month: date
    gate_on: bool
    benchmark_close: float
    benchmark_average: float
    targets: tuple[TargetName, ...]

    @property
    def symbols(self) -> set[str]:
        return {row.symbol for row in self.targets}


@dataclass(frozen=True)
class RuleCheck:
    step: str
    name: str
    passed: bool
    detail: str


@dataclass(frozen=True)
class ScanExplanation:
    result: ScanResult
    checks: tuple[RuleCheck, ...]


def _wide(panel: pd.DataFrame, column: str) -> pd.DataFrame:
    frame = panel.pivot_table(index="Date", columns="Symbol", values=column, aggfunc="last")
    frame.index = pd.to_datetime(frame.index)
    return frame.sort_index()


def panel_signal_month(panel: pd.DataFrame) -> date:
    """Month of the last close the scan is allowed to see."""
    close = _wide(panel, "Close")
    if len(close) < 14 or "NIFTYBEES" not in close.columns:
        raise ValueError("Need at least 14 month-end bars, including NIFTYBEES.")
    return close.index[-1].date()


def explain_sticky_leader(panel: pd.DataFrame, holdings: dict[str, float] | None = None) -> ScanExplanation:
    """Same list as ``scan_sticky_leader``, plus the rule checks behind it."""
    held = {symbol: float(weight) for symbol, weight in (holdings or {}).items() if weight > 0}
    close = _wide(panel, "Close")
    volume = _wide(panel, "Volume")
    signal_month = panel_signal_month(panel)
    bench = close["NIFTYBEES"]
    bench_close = float(bench.iloc[-1])
    bench_average = float(bench.iloc[-12:].mean())
    gate_on = bench_close >= bench_average
    aside = "" if gate_on else "Not used, the gate is off. "

    universe = [column for column in close.columns if column != "NIFTYBEES"]
    px = close.iloc[-1]
    extreme = (close.pct_change() > 1.5) | (close.pct_change() < -0.75)
    bad = extreme.iloc[-13:].any()
    median_volume = volume.iloc[-12:][universe].median()
    priced = px[universe][(px[universe] >= 20) & np.isfinite(px[universe])].index
    liquid = list(median_volume.reindex(priced).dropna().nlargest(200).index)
    raw = (close.iloc[-2][liquid] / close.iloc[-14][liquid] - 1).replace(
        [np.inf, -np.inf], np.nan
    ).dropna()
    blocked = bad.reindex(raw.index).fillna(False).astype(bool)
    momentum = raw.loc[~blocked]
    momentum = momentum.sort_values(ascending=False)
    average = close.rolling(10).mean().iloc[-1]
    eligible: list[str] = []
    for symbol in momentum.index:
        own_average = average.get(symbol, np.nan)
        own_close = px.get(symbol, np.nan)
        if np.isfinite(own_average) and np.isfinite(own_close) and float(own_close) >= float(own_average):
            eligible.append(str(symbol))

    ranked = [str(symbol) for symbol in momentum.index]
    ranked_set = set(ranked)
    eligible_set = set(eligible)
    confirmed = eligible[:SIDE_NAMES]
    keep = [symbol for symbol in held if symbol in eligible_set and symbol in ranked_set]
    chosen = list(keep)
    for symbol in confirmed:
        if symbol not in chosen:
            chosen.append(symbol)
        if len(chosen) == SIDE_NAMES:
            break
    if len(chosen) > SIDE_NAMES:
        chosen = sorted(chosen, key=lambda symbol: float(momentum.get(symbol, -np.inf)), reverse=True)[:SIDE_NAMES]

    positive = pd.Series({symbol: max(float(momentum.get(symbol, 0.0)), 0.0) for symbol in chosen})
    if positive.empty or float(positive.sum()) <= 0:
        weights = {symbol: 1.0 / len(chosen) for symbol in chosen} if chosen else {}
    else:
        weights = {symbol: float(value) / float(positive.sum()) for symbol, value in positive.items()}

    stock_targets = tuple(
        TargetName(
            symbol=symbol,
            weight=weights[symbol],
            rank=float(momentum.get(symbol, np.nan)),
            close=float(px[symbol]),
            average=float(average[symbol]),
        )
        for symbol in sorted(chosen, key=lambda symbol: weights[symbol], reverse=True)
    )
    targets = stock_targets if gate_on else ()
    result = ScanResult(signal_month, gate_on, bench_close, bench_average, targets)

    priced_set = set(priced)
    liquid_set = set(liquid)
    chosen_set = set(chosen)
    kept_names = [symbol for symbol in keep if symbol in chosen_set]
    added = [symbol for symbol in chosen if symbol not in set(keep)]
    weight_total = sum(row.weight for row in targets)
    checks = [
        RuleCheck(
            "gate",
            "NIFTYBEES",
            True,
            (
                f"Close {bench_close:.2f} against the 12-month average {bench_average:.2f}. "
                f"Gate {'on' if gate_on else 'off'}."
            ),
        ),
        RuleCheck(
            "price",
            "",
            True,
            f"{aside}{len(priced_set)} names close at ₹20 or higher.",
        ),
        RuleCheck(
            "liquidity",
            "",
            True,
            f"{aside}{len(liquid)} names remain after the top-200 volume screen.",
        ),
        RuleCheck(
            "extreme",
            "",
            True,
            f"{aside}{int(blocked.sum())} names dropped for a monthly return above +150% or below −75%.",
        ),
        RuleCheck(
            "rank",
            "",
            True,
            f"{aside}{len(ranked)} names ranked by the close at the prior month-end over the close 12 months before that, minus one.",
        ),
        RuleCheck(
            "average",
            "",
            True,
            f"{aside}{len(eligible)} names close at or above their own 10-month average.",
        ),
        RuleCheck(
            "fill",
            "",
            True,
            (
                f"{aside}Kept {', '.join(kept_names) or 'nobody'}. "
                f"Added {', '.join(added) or 'nobody'}. "
                f"The list has {len(chosen)} names."
            ),
        ),
        RuleCheck(
            "weights",
            "",
            (not gate_on) or not targets or abs(weight_total - 1) < 1e-6,
            (
                "Weights are not applied. The account goes to the deposit."
                if not gate_on
                else f"Positive ranks are scaled to 1. The weights sum to {weight_total:.6f}."
            ),
        ),
    ]
    if gate_on:
        for symbol in held:
            rank = float(momentum.get(symbol, np.nan))
            rank_text = "rank missing" if not np.isfinite(rank) else f"rank {rank:+.1%}"
            if symbol in chosen_set and weights.get(symbol, 0.0) > 0:
                checks.append(
                    RuleCheck(
                        "holding",
                        symbol,
                        True,
                        f"Still eligible, so it stays. Weight {weights[symbol]:.1%}, {rank_text}.",
                    )
                )
            elif symbol in chosen_set:
                checks.append(
                    RuleCheck(
                        "holding",
                        symbol,
                        True,
                        f"{rank_text} is not positive, so its weight is zero.",
                    )
                )
            else:
                checks.append(
                    RuleCheck(
                        "holding",
                        symbol,
                        False,
                        _drop_reason(
                            symbol,
                            px=px,
                            average=average,
                            priced=priced_set,
                            liquid=liquid_set,
                            bad=bad,
                            ranked=ranked_set,
                            eligible=eligible_set,
                            kept=symbol in keep,
                        ),
                    )
                )
        for row in targets:
            checks.append(
                RuleCheck(
                    "target",
                    row.symbol,
                    True,
                    (
                        f"Weight {row.weight:.1%}, rank {row.rank:+.1%}, "
                        f"close {row.close:.2f}, 10-month average {row.average:.2f}."
                    ),
                )
            )
    else:
        for symbol in held:
            checks.append(
                RuleCheck(
                    "holding",
                    symbol,
                    True,
                    "Gate is off. Sell at the next open and leave the money in the deposit.",
                )
            )
        checks.append(
            RuleCheck(
                "deposit",
                "Deposit",
                True,
                "The gate is off, so the stock list is set aside and the account goes into the deposit.",
            )
        )
    return ScanExplanation(result, tuple(checks))


def scan_sticky_leader(panel: pd.DataFrame, holdings: dict[str, float] | None = None) -> ScanResult:
    """Build the book from the last month in ``panel``.

    ``holdings`` is the book already owned, symbol to weight. An empty dict
    is a cash account: nothing is carried, and the list is the fresh top five.
    """
    return explain_sticky_leader(panel, holdings).result


def _drop_reason(
    symbol: str,
    *,
    px: pd.Series,
    average: pd.Series,
    priced: set[str],
    liquid: set[str],
    bad: pd.Series,
    ranked: set[str],
    eligible: set[str],
    kept: bool,
) -> str:
    if kept:
        return "More than five holdings are still eligible, and this rank is lower."
    own_close = px.get(symbol, np.nan) if symbol in px.index else np.nan
    if not np.isfinite(own_close):
        return "The month-end close is missing."
    if symbol not in priced or float(own_close) < 20:
        return f"Close {float(own_close):.2f} is below ₹20."
    if symbol not in liquid:
        return "Outside the 200 names with the highest median volume."
    flag = bad.get(symbol, False) if symbol in bad.index else False
    if pd.notna(flag) and bool(flag):
        return "A monthly return in the last 13 months is above +150% or below −75%."
    if symbol not in ranked:
        return "The rank window is missing a close."
    if symbol not in eligible:
        own_average = average.get(symbol, np.nan)
        average_text = f"{float(own_average):.2f}" if np.isfinite(own_average) else "missing"
        return f"Close {float(own_close):.2f} is below its 10-month average {average_text}."
    return "It is eligible and was not kept."
