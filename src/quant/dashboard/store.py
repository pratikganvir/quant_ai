"""SQLite ledger for the live strategy desk."""

from __future__ import annotations

import sqlite3
from pathlib import Path

SCANNER_ID = "sticky_fd_cash"
STRATEGY_ID = "average_only_sticky_fd_cash"
SCANNER_NAME = "Sticky leader, deposit while in cash"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS scanner (
    id TEXT PRIMARY KEY,
    strategy_id TEXT NOT NULL,
    name TEXT NOT NULL,
    enabled INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS ledger (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    strategy_id TEXT NOT NULL,
    run_id INTEGER,
    order_id INTEGER,
    posted_at TEXT NOT NULL,
    symbol TEXT NOT NULL,
    shares_delta REAL NOT NULL DEFAULT 0,
    cash_delta REAL NOT NULL DEFAULT 0,
    deposit_delta REAL NOT NULL DEFAULT 0,
    price REAL,
    note TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS scan_run (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scanner_id TEXT NOT NULL,
    started_at TEXT NOT NULL,
    signal_month TEXT NOT NULL,
    gate_on INTEGER NOT NULL,
    benchmark_close REAL NOT NULL,
    benchmark_average REAL NOT NULL,
    equity REAL NOT NULL,
    interest REAL NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS scan_check (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL,
    position INTEGER NOT NULL,
    step TEXT NOT NULL,
    name TEXT NOT NULL,
    passed INTEGER NOT NULL,
    detail TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS scan_order (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL,
    symbol TEXT NOT NULL,
    side TEXT NOT NULL,
    weight REAL,
    rank REAL,
    close REAL,
    average REAL,
    suggested REAL NOT NULL,
    reason TEXT NOT NULL,
    status TEXT NOT NULL,
    fill_quantity REAL,
    fill_price REAL,
    fill_date TEXT
);
"""


def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(_SCHEMA)
    conn.execute(
        """
        INSERT INTO scanner (id, strategy_id, name, enabled)
        VALUES (?, ?, ?, 0)
        ON CONFLICT(id) DO NOTHING
        """,
        (SCANNER_ID, STRATEGY_ID, SCANNER_NAME),
    )
    conn.commit()
    return conn


def scanner_row(conn: sqlite3.Connection, scanner_id: str) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM scanner WHERE id = ?", (scanner_id,)).fetchone()


def set_enabled(conn: sqlite3.Connection, scanner_id: str, enabled: bool) -> None:
    conn.execute("UPDATE scanner SET enabled = ? WHERE id = ?", (1 if enabled else 0, scanner_id))


def joined(conn: sqlite3.Connection, strategy_id: str) -> bool:
    row = conn.execute("SELECT 1 FROM ledger WHERE strategy_id = ? LIMIT 1", (strategy_id,)).fetchone()
    return row is not None


def strategy_ids(conn: sqlite3.Connection) -> list[str]:
    rows = conn.execute("SELECT DISTINCT strategy_id FROM ledger ORDER BY strategy_id").fetchall()
    return [row["strategy_id"] for row in rows]


def book(conn: sqlite3.Connection, strategy_id: str) -> tuple[float, float, dict[str, float]]:
    totals = conn.execute(
        """
        SELECT COALESCE(SUM(cash_delta), 0) AS cash, COALESCE(SUM(deposit_delta), 0) AS deposit
        FROM ledger WHERE strategy_id = ?
        """,
        (strategy_id,),
    ).fetchone()
    shares: dict[str, float] = {}
    for row in conn.execute(
        """
        SELECT symbol, SUM(shares_delta) AS shares
        FROM ledger
        WHERE strategy_id = ? AND shares_delta != 0
        GROUP BY symbol
        """,
        (strategy_id,),
    ):
        if row["shares"] > 1e-9:
            shares[str(row["symbol"])] = float(row["shares"])
    return float(totals["cash"]), float(totals["deposit"]), shares


def last_funding_signal(conn: sqlite3.Connection, strategy_id: str) -> str | None:
    row = conn.execute(
        """
        SELECT MAX(scan_run.signal_month) AS signal_month
        FROM ledger
        JOIN scan_run ON scan_run.id = ledger.run_id
        WHERE ledger.strategy_id = ?
          AND ledger.deposit_delta > 0
          AND ledger.note NOT LIKE 'interest %'
        """,
        (strategy_id,),
    ).fetchone()
    if row is None or row["signal_month"] is None:
        return None
    return str(row["signal_month"])


def interest_posted(conn: sqlite3.Connection, strategy_id: str, signal_month: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM ledger WHERE strategy_id = ? AND note = ? LIMIT 1",
        (strategy_id, f"interest {signal_month}"),
    ).fetchone()
    return row is not None


def trade_prices(conn: sqlite3.Connection) -> dict[str, float]:
    prices: dict[str, float] = {}
    for row in conn.execute(
        """
        SELECT symbol, price FROM ledger
        WHERE shares_delta != 0 AND price IS NOT NULL
        ORDER BY id
        """
    ):
        prices[str(row["symbol"])] = float(row["price"])
    return prices


def insert_run(conn: sqlite3.Connection, row: dict) -> int:
    cursor = conn.execute(
        """
        INSERT INTO scan_run (
            scanner_id, started_at, signal_month, gate_on,
            benchmark_close, benchmark_average, equity, interest
        ) VALUES (:scanner_id, :started_at, :signal_month, :gate_on,
                  :benchmark_close, :benchmark_average, :equity, :interest)
        """,
        row,
    )
    return int(cursor.lastrowid)


def insert_checks(conn: sqlite3.Connection, run_id: int, checks: list[tuple]) -> None:
    conn.executemany(
        """
        INSERT INTO scan_check (run_id, position, step, name, passed, detail)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        [(run_id, index, step, name, 1 if passed else 0, detail) for index, (step, name, passed, detail) in enumerate(checks)],
    )


def insert_order(conn: sqlite3.Connection, run_id: int, order: dict) -> None:
    order = dict(order)
    order["run_id"] = run_id
    conn.execute(
        """
        INSERT INTO scan_order (
            run_id, symbol, side, weight, rank, close, average, suggested, reason, status
        ) VALUES (
            :run_id, :symbol, :side, :weight, :rank, :close, :average, :suggested, :reason, 'pending'
        )
        """,
        order,
    )


def insert_ledger(conn: sqlite3.Connection, row: dict) -> None:
    conn.execute(
        """
        INSERT INTO ledger (
            strategy_id, run_id, order_id, posted_at, symbol,
            shares_delta, cash_delta, deposit_delta, price, note
        ) VALUES (
            :strategy_id, :run_id, :order_id, :posted_at, :symbol,
            :shares_delta, :cash_delta, :deposit_delta, :price, :note
        )
        """,
        row,
    )


def runs(conn: sqlite3.Connection, scanner_id: str) -> list[sqlite3.Row]:
    return list(
        conn.execute(
            "SELECT * FROM scan_run WHERE scanner_id = ? ORDER BY id DESC",
            (scanner_id,),
        )
    )


def run_row(conn: sqlite3.Connection, run_id: int) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM scan_run WHERE id = ?", (run_id,)).fetchone()


def check_rows(conn: sqlite3.Connection, run_id: int) -> list[sqlite3.Row]:
    return list(conn.execute("SELECT * FROM scan_check WHERE run_id = ? ORDER BY position", (run_id,)))


def order_rows(conn: sqlite3.Connection, run_id: int) -> list[sqlite3.Row]:
    return list(conn.execute("SELECT * FROM scan_order WHERE run_id = ? ORDER BY id", (run_id,)))


def order_row(conn: sqlite3.Connection, order_id: int) -> sqlite3.Row | None:
    return conn.execute(
        """
        SELECT scan_order.*, scan_run.scanner_id, scanner.strategy_id
        FROM scan_order
        JOIN scan_run ON scan_run.id = scan_order.run_id
        JOIN scanner ON scanner.id = scan_run.scanner_id
        WHERE scan_order.id = ?
        """,
        (order_id,),
    ).fetchone()


def mark_order(conn: sqlite3.Connection, order_id: int, status: str, quantity: float | None, price: float | None, traded_on: str | None) -> None:
    conn.execute(
        """
        UPDATE scan_order
        SET status = ?, fill_quantity = ?, fill_price = ?, fill_date = ?
        WHERE id = ?
        """,
        (status, quantity, price, traded_on, order_id),
    )
