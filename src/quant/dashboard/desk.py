"""Live sleeves, scanner runs, and the fills that update them."""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

import pandas as pd

from quant.dashboard import store
from quant.research.sticky_fd_decision import decide_sticky_fd
from quant.research.sticky_leader_scan import RuleCheck, panel_signal_month
from quant.research.sticky_leader_schedule import IST

DEPOSIT_RATE = 0.07


class DeskError(Exception):
    """A desk action the page can show back to the operator."""


@dataclass(frozen=True)
class ScannerStatus:
    id: str
    strategy_id: str
    name: str
    enabled: bool


@dataclass(frozen=True)
class RunSummary:
    id: int
    started_at: str
    signal_month: str
    gate_on: bool
    interest: float


@dataclass(frozen=True)
class CheckView:
    step: str
    name: str
    passed: bool
    detail: str


@dataclass(frozen=True)
class OrderView:
    id: int
    symbol: str
    side: str
    label: str
    weight: float | None
    rank: float | None
    close: float | None
    average: float | None
    suggested: float
    reason: str
    status: str
    fill_quantity: float | None
    fill_price: float | None
    fill_date: str | None


@dataclass(frozen=True)
class RunDetail:
    id: int
    scanner_id: str
    strategy_id: str
    started_at: str
    signal_month: str
    gate_on: bool
    benchmark_close: float
    benchmark_average: float
    equity: float
    interest: float
    checks: tuple[CheckView, ...]
    orders: tuple[OrderView, ...]


@dataclass(frozen=True)
class PositionView:
    symbol: str
    shares: float
    price: float | None
    value: float | None


@dataclass(frozen=True)
class SleeveView:
    strategy_id: str
    title: str
    cash: float
    deposit: float
    equity: float
    positions: tuple[PositionView, ...]


@dataclass(frozen=True)
class CombinedLine:
    symbol: str
    shares: float
    price: float | None
    value: float | None
    sleeves: tuple[tuple[str, float], ...]


@dataclass(frozen=True)
class PortfolioView:
    sleeves: tuple[SleeveView, ...]
    combined: tuple[CombinedLine, ...]
    cash: float
    deposit: float
    equity: float


class Desk:
    def __init__(self, path: Path) -> None:
        self.path = path

    def scanners(self) -> list[ScannerStatus]:
        with self._session() as conn:
            row = store.scanner_row(conn, store.SCANNER_ID)
        return [_status(row)] if row is not None else []

    def scanner(self, scanner_id: str) -> ScannerStatus:
        with self._session() as conn:
            row = store.scanner_row(conn, scanner_id)
        if row is None:
            raise DeskError("Scanner not found.")
        return _status(row)

    def set_enabled(self, scanner_id: str, enabled: bool) -> None:
        with self._session() as conn:
            if store.scanner_row(conn, scanner_id) is None:
                raise DeskError("Scanner not found.")
            store.set_enabled(conn, scanner_id, enabled)

    def runs(self, scanner_id: str) -> list[RunSummary]:
        self.scanner(scanner_id)
        with self._session() as conn:
            rows = store.runs(conn, scanner_id)
        return [
            RunSummary(
                id=int(row["id"]),
                started_at=row["started_at"],
                signal_month=row["signal_month"],
                gate_on=bool(row["gate_on"]),
                interest=float(row["interest"]),
            )
            for row in rows
        ]

    def run(self, run_id: int) -> RunDetail:
        with self._session() as conn:
            row = store.run_row(conn, run_id)
            if row is None:
                raise DeskError("Run not found.")
            scanner = store.scanner_row(conn, row["scanner_id"])
            checks = store.check_rows(conn, run_id)
            orders = store.order_rows(conn, run_id)
        return RunDetail(
            id=int(row["id"]),
            scanner_id=row["scanner_id"],
            strategy_id=scanner["strategy_id"],
            started_at=row["started_at"],
            signal_month=row["signal_month"],
            gate_on=bool(row["gate_on"]),
            benchmark_close=float(row["benchmark_close"]),
            benchmark_average=float(row["benchmark_average"]),
            equity=float(row["equity"]),
            interest=float(row["interest"]),
            checks=tuple(
                CheckView(step=item["step"], name=item["name"], passed=bool(item["passed"]), detail=item["detail"])
                for item in checks
            ),
            orders=tuple(_order_view(item) for item in orders),
        )

    def run_scanner(self, scanner_id: str, panel: pd.DataFrame) -> int:
        with self._session() as conn:
            scanner = store.scanner_row(conn, scanner_id)
            if scanner is None:
                raise DeskError("Scanner not found.")
            if not scanner["enabled"]:
                raise DeskError("The scanner is off.")
            strategy_id = scanner["strategy_id"]
            if not store.joined(conn, strategy_id):
                raise DeskError("Join the strategy and set its cash before running the scanner.")
            try:
                signal_month = panel_signal_month(panel).isoformat()
            except ValueError as exc:
                raise DeskError(str(exc)) from exc
            cash, deposit, positions = store.book(conn, strategy_id)
            interest = _interest_due(conn, strategy_id, signal_month, deposit, positions)
            decision_deposit = deposit + interest
            try:
                decision = decide_sticky_fd(panel, positions, cash, decision_deposit)
            except ValueError as exc:
                raise DeskError(str(exc)) from exc
            checks: list[RuleCheck] = list(decision.checks)
            if interest > 0:
                checks.append(
                    RuleCheck(
                        "interest",
                        "Deposit",
                        True,
                        (
                            f"Credited ₹{interest:,.2f} for {signal_month}. "
                            "The deposit pays 7% a year, one month at a time."
                        ),
                    )
                )
            run_id = store.insert_run(
                conn,
                {
                    "scanner_id": scanner_id,
                    "started_at": datetime.now(IST).strftime("%Y-%m-%d %H:%M"),
                    "signal_month": decision.result.signal_month.isoformat(),
                    "gate_on": 1 if decision.result.gate_on else 0,
                    "benchmark_close": decision.result.benchmark_close,
                    "benchmark_average": decision.result.benchmark_average,
                    "equity": decision.equity,
                    "interest": interest,
                },
            )
            if interest > 0:
                store.insert_ledger(
                    conn,
                    _ledger(
                        strategy_id,
                        run_id,
                        None,
                        symbol="Deposit",
                        deposit_delta=interest,
                        note=f"interest {signal_month}",
                    ),
                )
            store.insert_checks(
                conn,
                run_id,
                [(item.step, item.name, item.passed, item.detail) for item in checks],
            )
            for order in decision.orders:
                store.insert_order(
                    conn,
                    run_id,
                    {
                        "symbol": order.symbol,
                        "side": order.side,
                        "weight": order.weight,
                        "rank": order.rank,
                        "close": order.close,
                        "average": order.average,
                        "suggested": order.suggested,
                        "reason": order.reason,
                    },
                )
            return run_id

    def record_fill(self, order_id: int, quantity: float, price: float | None, traded_on: str) -> int:
        try:
            day = date.fromisoformat(traded_on)
        except ValueError as exc:
            raise DeskError("Use a date as YYYY-MM-DD.") from exc
        if quantity <= 0:
            raise DeskError("Quantity has to be above zero.")
        with self._session() as conn:
            order = store.order_row(conn, order_id)
            if order is None:
                raise DeskError("Order not found.")
            if order["status"] != "pending":
                raise DeskError("That order is already recorded.")
            strategy_id = order["strategy_id"]
            cash, deposit, positions = store.book(conn, strategy_id)
            side = order["side"]
            fill_price = price
            shares_delta = 0.0
            cash_delta = 0.0
            deposit_delta = 0.0
            symbol = order["symbol"]
            if side in {"buy", "sell"}:
                if price is None or price <= 0:
                    raise DeskError("Price has to be above zero.")
                if side == "buy":
                    cost = quantity * price
                    if cost > cash + 1e-6:
                        raise DeskError("Not enough cash.")
                    shares_delta = quantity
                    cash_delta = -cost
                else:
                    held = positions.get(symbol, 0.0)
                    if quantity > held + 1e-6:
                        raise DeskError("Not enough shares.")
                    shares_delta = -quantity
                    cash_delta = quantity * price
            elif side == "deposit":
                if quantity > cash + 1e-6:
                    raise DeskError("Not enough cash to move into the deposit.")
                fill_price = None
                symbol = "Deposit"
                cash_delta = -quantity
                deposit_delta = quantity
            elif side == "close_deposit":
                if quantity > deposit + 1e-6:
                    raise DeskError("The deposit does not have that much.")
                fill_price = None
                symbol = "Deposit"
                cash_delta = quantity
                deposit_delta = -quantity
            else:
                raise DeskError("That order cannot be recorded.")
            store.insert_ledger(
                conn,
                _ledger(
                    strategy_id,
                    int(order["run_id"]),
                    order_id,
                    symbol=symbol,
                    shares_delta=shares_delta,
                    cash_delta=cash_delta,
                    deposit_delta=deposit_delta,
                    price=fill_price,
                    note=order["reason"],
                ),
            )
            store.mark_order(conn, order_id, "done", quantity, fill_price, day.isoformat())
            return int(order["run_id"])

    def skip_order(self, order_id: int) -> int:
        with self._session() as conn:
            order = store.order_row(conn, order_id)
            if order is None:
                raise DeskError("Order not found.")
            if order["status"] != "pending":
                raise DeskError("That order is already recorded.")
            store.mark_order(conn, order_id, "skipped", None, None, None)
            return int(order["run_id"])

    def join(self, strategy_id: str, cash: float) -> None:
        if cash <= 0:
            raise DeskError("Cash has to be above zero.")
        with self._session() as conn:
            if store.joined(conn, strategy_id):
                raise DeskError("That strategy already has a live book.")
            store.insert_ledger(
                conn,
                _ledger(strategy_id, None, None, cash_delta=cash, note="Opening cash"),
            )

    def portfolio(self, prices: dict[str, float], titles: dict[str, str] | None = None) -> PortfolioView:
        titles = titles or {}
        with self._session() as conn:
            ids = store.strategy_ids(conn)
            marks = store.trade_prices(conn)
            books = {strategy_id: store.book(conn, strategy_id) for strategy_id in ids}
        marks.update(prices)
        sleeves: list[SleeveView] = []
        combined: dict[str, list[tuple[str, float]]] = {}
        total_cash = 0.0
        total_deposit = 0.0
        total_equity = 0.0
        for strategy_id in ids:
            cash, deposit, positions = books[strategy_id]
            title = titles.get(strategy_id, strategy_id)
            rows: list[PositionView] = []
            equity = cash + deposit
            for symbol in sorted(positions):
                shares = positions[symbol]
                price = marks.get(symbol)
                value = None if price is None else shares * price
                if value is not None:
                    equity += value
                rows.append(PositionView(symbol, shares, price, value))
                combined.setdefault(symbol, []).append((title, shares))
            sleeves.append(SleeveView(strategy_id, title, cash, deposit, equity, tuple(rows)))
            total_cash += cash
            total_deposit += deposit
            total_equity += equity
        lines = []
        for symbol in sorted(combined):
            parts = tuple(combined[symbol])
            shares = sum(part[1] for part in parts)
            price = marks.get(symbol)
            value = None if price is None else shares * price
            lines.append(CombinedLine(symbol, shares, price, value, parts))
        sleeves.sort(key=lambda item: item.title.lower())
        return PortfolioView(tuple(sleeves), tuple(lines), total_cash, total_deposit, total_equity)

    @contextmanager
    def _session(self):
        conn = store.connect(self.path)
        try:
            yield conn
        except Exception:
            conn.rollback()
            raise
        else:
            conn.commit()
        finally:
            conn.close()


def month_end_prices(path: Path) -> dict[str, float]:
    if not path.is_file():
        return {}
    frame = pd.read_parquet(path, columns=["Date", "Symbol", "Close"])
    frame["Date"] = pd.to_datetime(frame["Date"])
    last = frame["Date"].max()
    if pd.isna(last):
        return {}
    spot = frame.loc[frame["Date"] == last, ["Symbol", "Close"]]
    return {
        str(symbol): float(close)
        for symbol, close in spot.itertuples(index=False)
        if pd.notna(close)
    }


def _interest_due(
    conn,
    strategy_id: str,
    signal_month: str,
    deposit: float,
    positions: dict[str, float],
) -> float:
    if deposit <= 1e-9 or positions:
        return 0.0
    funding = store.last_funding_signal(conn, strategy_id)
    if funding is None or signal_month <= funding:
        return 0.0
    if store.interest_posted(conn, strategy_id, signal_month):
        return 0.0
    return round(deposit * DEPOSIT_RATE / 12, 2)


def _status(row) -> ScannerStatus:
    return ScannerStatus(
        id=row["id"],
        strategy_id=row["strategy_id"],
        name=row["name"],
        enabled=bool(row["enabled"]),
    )


def _order_view(row) -> OrderView:
    return OrderView(
        id=int(row["id"]),
        symbol=row["symbol"],
        side=row["side"],
        label=_label(row["side"], row["reason"]),
        weight=None if row["weight"] is None else float(row["weight"]),
        rank=None if row["rank"] is None else float(row["rank"]),
        close=None if row["close"] is None else float(row["close"]),
        average=None if row["average"] is None else float(row["average"]),
        suggested=float(row["suggested"]),
        reason=row["reason"],
        status=row["status"],
        fill_quantity=None if row["fill_quantity"] is None else float(row["fill_quantity"]),
        fill_price=None if row["fill_price"] is None else float(row["fill_price"]),
        fill_date=row["fill_date"],
    )


def _label(side: str, reason: str) -> str:
    if side == "deposit":
        return "Move to deposit"
    if side == "close_deposit":
        return "Close deposit"
    if reason.startswith("Resize up"):
        return "Resize up"
    if reason.startswith("Resize down"):
        return "Resize down"
    if side == "buy":
        return "Buy"
    if side == "sell":
        return "Sell"
    return side


def _ledger(
    strategy_id: str,
    run_id: int | None,
    order_id: int | None,
    *,
    symbol: str = "",
    shares_delta: float = 0.0,
    cash_delta: float = 0.0,
    deposit_delta: float = 0.0,
    price: float | None = None,
    note: str,
) -> dict:
    return {
        "strategy_id": strategy_id,
        "run_id": run_id,
        "order_id": order_id,
        "posted_at": datetime.now(IST).strftime("%Y-%m-%d %H:%M"),
        "symbol": symbol,
        "shares_delta": shares_delta,
        "cash_delta": cash_delta,
        "deposit_delta": deposit_delta,
        "price": price,
        "note": note,
    }
