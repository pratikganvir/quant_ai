"""Rebuild a dated book from round-trip trades so a page can step through it."""

from __future__ import annotations

import math
from datetime import date

import pandas as pd

_ENTRY = ("entry date", "entry")
_EXIT = ("exit date", "exit")
_SYMBOL = ("stock", "symbol", "name", "strike")
_ENTRY_PX = ("entry price", "entry px")
_EXIT_PX = ("exit price", "exit px")
_RETURN = ("return %", "return", "ret", "ret on debit")
_PNL = ("pnl",)
_CUM = ("cumulative %", "cumulative")
STARTING_CAPITAL = 100_000


def build_books(sources: list[tuple]) -> list[dict]:
    books = []
    for item in sources:
        name, records = item[0], item[1]
        path = item[2] if len(item) > 2 else None
        frames = _priced_frames(records, path)
        if frames:
            books.append({"source": name, "frames": frames})
            continue
        frames = build_timeline(records)
        if not frames:
            continue
        pnl = _pnl_by_exit(records)
        if pnl:
            running = 0.0
            seen = False
            for frame in frames:
                day = date.fromisoformat(frame["date"])
                for exit_day, amount in pnl:
                    if exit_day == day:
                        running += amount
                        seen = True
                frame["account"] = round(running, 2) if seen else None
                frame["account_text"] = _rupees(running) if seen else "₹0"
                frame["gain_text"] = "realized" if seen else "nothing closed yet"
                frame["pnl_book"] = True
        books.append({"source": name, "frames": frames})
    return books


def build_timeline(records: list[dict]) -> list[dict] | None:
    trips = [trip for record in records if (trip := _trip(record)) is not None]
    if not trips:
        return None
    marks = sorted(
        ((trip["exit"], trip["account"]) for trip in trips if trip["account"] is not None),
        key=lambda item: item[0],
    )
    multiple_book = bool(marks)
    frames = []
    for day in _frame_dates(trips):
        held = [trip for trip in trips if trip["entry"] <= day < trip["exit"]]
        sold = [trip for trip in trips if trip["exit"] == day]
        account, mark_day = _account_on(day, marks)
        frames.append(
            {
                "date": day.isoformat(),
                "label": _label_date(day),
                "account": None if account is None else round(account, 2),
                "account_text": _multiple_text(account) if multiple_book else "—",
                "gain_text": _gain_text(account) if multiple_book else "",
                "mark_label": "" if mark_day is None or mark_day == day else _label_date(mark_day),
                "held": [_held_row(trip, day) for trip in sorted(held, key=lambda trip: trip["symbol"])],
                "sold": [_sold_row(trip) for trip in sorted(sold, key=_sold_sort)],
                "pnl_book": False,
            }
        )
    return frames or None


def _priced_frames(records: list[dict], path) -> list[dict] | None:
    """Mark the book with monthly opens so open positions have a rupee P&L."""
    if path is None:
        return None
    curve = _portfolio_curve(path)
    prices = _monthly_prices()
    if curve is None or prices is None:
        return None
    trips = [trip for record in records if (trip := _trip(record)) is not None]
    stock_trips = [trip for trip in trips if trip["symbol"] != "Deposit"]
    if not stock_trips:
        return None
    opens, closes = prices
    state: dict[str, list[float]] = {}
    realized = 0.0
    frames = []
    for day, multiple in curve:
        stamp = pd.Timestamp(day)
        if stamp not in opens.index:
            continue
        account_rupees = STARTING_CAPITAL * multiple
        opened = opens.loc[stamp]
        names = [trip for trip in stock_trips if trip["entry"] <= day < trip["exit"]]
        weights = _weights(stamp, [trip["symbol"] for trip in names], closes)
        priced = {}
        for trip in names:
            price = opened.get(trip["symbol"], float("nan"))
            if pd.notna(price) and float(price) > 0 and trip["symbol"] in weights:
                priced[trip["symbol"]] = (trip, float(price), weights[trip["symbol"]])
        if priced:
            scale = sum(item[2] for item in priced.values())
            if scale > 0:
                priced = {
                    symbol: (trip, price, weight / scale) for symbol, (trip, price, weight) in priced.items()
                }
        target = {symbol: weight * account_rupees / price for symbol, (_, price, weight) in priced.items()}
        sold_rows = []
        for symbol in list(state):
            shares, cost = state[symbol]
            price = opened.get(symbol, float("nan"))
            if not (pd.notna(price) and float(price) > 0):
                state.pop(symbol, None)
                continue
            price = float(price)
            new_shares = target.get(symbol, 0.0)
            if new_shares < shares:
                average = cost / shares if shares else 0.0
                booked = (shares - new_shares) * (price - average)
                realized += booked
                entry = _entry_of(symbol, day, stock_trips)
                if symbol not in target:
                    sold_rows.append(
                        _marked_sale(symbol, entry, price, booked, average, shares - new_shares)
                    )
                if new_shares <= 1e-8:
                    state.pop(symbol, None)
                else:
                    state[symbol] = [new_shares, average * new_shares]
            else:
                state[symbol] = [new_shares, cost + (new_shares - shares) * price]
            target.pop(symbol, None)
        for symbol, shares in target.items():
            state[symbol] = [shares, shares * priced[symbol][1]]
        if not names:
            realized = account_rupees - STARTING_CAPITAL
            state.clear()
        raw_rows = []
        raw_sum = 0.0
        for symbol, (shares, cost) in state.items():
            price = float(opened[symbol])
            raw = shares * price - cost
            raw_sum += raw
            entry = _entry_of(symbol, day, stock_trips)
            entry_px = entry[1] if entry else None
            price_pct = None if not entry_px else price / entry_px - 1
            raw_rows.append((symbol, entry, price, raw, price_pct, shares * price))
        official = account_rupees - STARTING_CAPITAL
        if not names:
            realized = official
            unrealized = 0.0
        else:
            unrealized = official - realized
        scale = unrealized / raw_sum if abs(raw_sum) > 1 else 1.0
        held_rows = []
        drafted = []
        for symbol, entry, mark_px, raw, price_pct, market in sorted(raw_rows, key=lambda item: item[0]):
            drafted.append((symbol, entry, mark_px, raw * scale, price_pct, market))
        market_sum = sum(item[5] for item in drafted)
        value_scale = account_rupees / market_sum if names and market_sum > 0 else 1.0
        for symbol, entry, _mark_px, rupees, price_pct, market in drafted:
            value = market * value_scale
            invested = value - rupees
            tone = "up" if rupees > 0 else "down" if rupees < 0 else ""
            held_rows.append(
                {
                    "symbol": symbol,
                    "entry": _label_date(entry[0]) if entry else "—",
                    "entry_px": _price(entry[1] if entry else None),
                    "held": _held_label(entry[0], day) if entry else "—",
                    "move": "—" if price_pct is None else f"{price_pct * 100:+.1f}%",
                    "invested": invested,
                    "value": value,
                    "invested_text": _inr(invested),
                    "value_text": _inr(value),
                    "pnl": _inr(rupees, signed=True),
                    "tone": tone,
                }
            )
        if not names and any(trip["symbol"] == "Deposit" and trip["entry"] <= day < trip["exit"] for trip in trips):
            held_rows.append(
                {
                    "symbol": "Deposit",
                    "entry": "",
                    "entry_px": "—",
                    "held": "Cash",
                    "move": "—",
                    "invested": account_rupees,
                    "value": account_rupees,
                    "invested_text": _inr(account_rupees),
                    "value_text": _inr(account_rupees),
                    "pnl": _inr(0, signed=True),
                    "tone": "",
                }
            )
        frames.append(
            {
                "date": day.isoformat(),
                "label": _label_date(day),
                "account": multiple,
                "account_text": _inr(account_rupees),
                "gain_text": _inr(official, signed=True) + " total",
                "mark_label": "",
                "held": held_rows,
                "sold": sorted(sold_rows, key=lambda row: row["symbol"]),
                "pnl_book": False,
                "realized_text": _inr(realized, signed=True),
                "realized_pct": _capital_pct(realized),
                "unrealized_text": _inr(unrealized, signed=True),
                "unrealized_pct": _capital_pct(unrealized),
            }
        )
    return frames or None


def _entry_of(symbol: str, day: date, trips: list[dict]):
    found = [trip for trip in trips if trip["symbol"] == symbol and trip["entry"] <= day < trip["exit"]]
    if not found:
        found = [trip for trip in trips if trip["symbol"] == symbol and trip["exit"] == day]
    if not found:
        return None
    trip = found[-1]
    return trip["entry"], trip["entry_px"]


def _marked_sale(symbol: str, entry, price: float, booked: float, average: float, shares: float) -> dict:
    entry_px = entry[1] if entry else None
    move = None if not entry_px else price / entry_px - 1
    invested = shares * average
    value = shares * price
    tone = "up" if booked > 0 else "down" if booked < 0 else ""
    return {
        "symbol": symbol,
        "entry": _label_date(entry[0]) if entry else "—",
        "entry_px": _price(entry_px),
        "exit_px": _price(price),
        "result": "—" if move is None else f"{move * 100:+.1f}%",
        "invested": invested,
        "value": value,
        "invested_text": _inr(invested),
        "value_text": _inr(value),
        "pnl": _inr(booked, signed=True),
        "tone": tone,
    }


def _weights(day: pd.Timestamp, names: list[str], closes: pd.DataFrame) -> dict[str, float]:
    if not names or day not in closes.index:
        return {}
    loc = closes.index.get_loc(day)
    if isinstance(loc, slice):
        return {name: 1 / len(names) for name in names}
    loc = int(loc)
    if loc < 14:
        return {name: 1 / len(names) for name in names}
    ranks = {}
    for name in names:
        latest = closes.iloc[loc - 2].get(name, float("nan"))
        base = closes.iloc[loc - 14].get(name, float("nan"))
        if pd.notna(latest) and pd.notna(base) and float(base) > 0:
            ranks[name] = max(float(latest) / float(base) - 1, 0.0)
        else:
            ranks[name] = 0.0
    total = sum(ranks.values())
    if total <= 0:
        return {name: 1 / len(names) for name in names}
    return {name: ranks[name] / total for name in names}


def _portfolio_curve(path) -> list[tuple[date, float]] | None:
    try:
        frame = pd.read_excel(path, sheet_name="Portfolio")
    except (OSError, ValueError, ImportError, KeyError):
        return None
    if "Date" not in frame.columns or "Account (growth of ₹1)" not in frame.columns:
        return None
    curve = []
    for stamp, multiple in zip(frame["Date"], frame["Account (growth of ₹1)"], strict=False):
        day = _as_date(stamp)
        number = _num(multiple)
        if day is None or number is None:
            continue
        curve.append((day, number))
    return curve or None


_PRICE_CACHE: tuple[pd.DataFrame, pd.DataFrame] | None = None


def _monthly_prices() -> tuple[pd.DataFrame, pd.DataFrame] | None:
    global _PRICE_CACHE
    if _PRICE_CACHE is not None:
        return _PRICE_CACHE
    path = _repo_root() / "data" / "cache" / "full_universe_monthly.parquet"
    if not path.is_file():
        return None
    frame = pd.read_parquet(path, columns=["Date", "Symbol", "Open", "Close"])
    frame["Date"] = pd.to_datetime(frame["Date"])
    opens = frame.pivot(index="Date", columns="Symbol", values="Open").sort_index()
    closes = frame.pivot(index="Date", columns="Symbol", values="Close").sort_index()
    _PRICE_CACHE = (opens, closes)
    return _PRICE_CACHE


def _repo_root():
    from pathlib import Path

    return Path(__file__).resolve().parents[3]


def _held_label(start: date, day: date) -> str:
    months = (day.year - start.year) * 12 + (day.month - start.month)
    if months <= 0:
        return "Bought today"
    if months == 1:
        return "1 month"
    return f"{months} months"


def _capital_pct(amount: float) -> str:
    pct = amount / STARTING_CAPITAL * 100
    sign = "+" if pct > 0 else "-" if pct < 0 else ""
    whole, frac = f"{abs(pct):.1f}".split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.append(head[-2:])
            head = head[:-2]
        if head:
            groups.append(head)
        whole = ",".join(reversed(groups)) + "," + tail
    return f"{sign}{whole}.{frac}%"


def _trip(record: dict) -> dict | None:
    fields = {_key(key): value for key, value in record.items()}
    entry = _as_date(_pick(fields, _ENTRY))
    exit_ = _as_date(_pick(fields, _EXIT))
    if entry is None or exit_ is None or exit_ < entry:
        return None
    symbol = _pick(fields, _SYMBOL)
    name = _symbol_name(symbol)
    account = _num(_pick(fields, _CUM))
    return {
        "symbol": name,
        "entry": entry,
        "exit": exit_,
        "entry_px": _num(_pick(fields, _ENTRY_PX)),
        "exit_px": _num(_pick(fields, _EXIT_PX)),
        "ret": _num(_pick(fields, _RETURN)),
        "pnl": _num(_pick(fields, _PNL)),
        "account": None if account is None else 1.0 + account,
    }


def _frame_dates(trips: list[dict]) -> list[date]:
    events = sorted({trip["entry"] for trip in trips} | {trip["exit"] for trip in trips})
    if events and all(day.day == 1 for day in events):
        start = events[0].replace(day=1)
        end = events[-1].replace(day=1)
        return [stamp.date() for stamp in pd.date_range(start, end, freq="MS")]
    return events


def _account_on(day: date, marks: list[tuple[date, float]]) -> tuple[float | None, date | None]:
    found: tuple[float | None, date | None] = (None, None)
    for mark_day, value in marks:
        if mark_day <= day:
            found = (value, mark_day)
        else:
            break
    return found


def _pnl_by_exit(records: list[dict]) -> list[tuple[date, float]]:
    amounts = []
    for record in records:
        fields = {_key(key): value for key, value in record.items()}
        if _num(_pick(fields, _CUM)) is not None:
            return []
        exit_ = _as_date(_pick(fields, _EXIT))
        pnl = _num(_pick(fields, _PNL))
        if exit_ is None or pnl is None:
            continue
        amounts.append((exit_, pnl))
    return amounts


def _held_row(trip: dict, day: date) -> dict:
    months = (day.year - trip["entry"].year) * 12 + (day.month - trip["entry"].month)
    return {
        "symbol": trip["symbol"],
        "entry": _label_date(trip["entry"]),
        "entry_px": _price(trip["entry_px"]),
        "held": "Bought today" if months <= 0 else f"{months} month" if months == 1 else f"{months} months",
    }


def _sold_row(trip: dict) -> dict:
    result, tone = _result(trip)
    return {
        "symbol": trip["symbol"],
        "entry": _label_date(trip["entry"]),
        "entry_px": _price(trip["entry_px"]),
        "exit_px": _price(trip["exit_px"]),
        "result": result,
        "tone": tone,
    }


def _sold_sort(trip: dict) -> tuple:
    score = trip["ret"] if trip["ret"] is not None else trip["pnl"] or 0
    return (-score, trip["symbol"])


def _result(trip: dict) -> tuple[str, str]:
    if trip["ret"] is not None:
        tone = "up" if trip["ret"] > 0 else "down" if trip["ret"] < 0 else ""
        return f"{trip['ret'] * 100:+.1f}%", tone
    if trip["pnl"] is not None:
        tone = "up" if trip["pnl"] > 0 else "down" if trip["pnl"] < 0 else ""
        return _rupees(trip["pnl"]), tone
    return "—", ""


def _multiple_text(account: float | None) -> str:
    multiple = 1.0 if account is None else account
    return _inr(STARTING_CAPITAL * multiple)


def _gain_text(account: float | None) -> str:
    if account is None:
        return "starting ₹1,00,000, no sale yet"
    return f"{_inr(STARTING_CAPITAL * (account - 1), signed=True)} from ₹1,00,000"


def _inr(amount: float, signed: bool = False) -> str:
    sign = ""
    if amount < 0:
        sign = "-"
    elif signed and amount > 0:
        sign = "+"
    whole, frac = f"{abs(amount):.2f}".split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.append(head[-2:])
            head = head[:-2]
        if head:
            groups.append(head)
        whole = ",".join(reversed(groups)) + "," + tail
    return f"{sign}₹{whole}.{frac}"


def _rupees(value: float) -> str:
    sign = "+" if value > 0 else ""
    if abs(value) >= 100:
        return f"{sign}₹{value:,.0f}"
    return f"{sign}₹{value:,.2f}"


def _price(value: float | None) -> str:
    if value is None:
        return "—"
    if abs(value - round(value)) < 1e-9 and abs(value) >= 100:
        return f"₹{value:,.0f}"
    return f"₹{value:,.2f}"


def _symbol_name(symbol: object) -> str:
    if symbol is None or (isinstance(symbol, float) and math.isnan(symbol)):
        return "—"
    if isinstance(symbol, float) and symbol.is_integer():
        return str(int(symbol))
    text = str(symbol).strip()
    if text.upper() == "FD":
        return "Deposit"
    return text or "—"


def _label_date(day: date) -> str:
    return day.strftime("%-d %b %Y")


def _pick(fields: dict, names: tuple[str, ...]):
    for name in names:
        if name in fields:
            return fields[name]
    return None


def _key(key: object) -> str:
    return " ".join(str(key).strip().lower().replace("_", " ").split())


def _as_date(value: object) -> date | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, float) and math.isnan(value):
        return None
    if isinstance(value, date) and not hasattr(value, "to_pydatetime"):
        return value
    parsed = pd.to_datetime(value, errors="coerce")
    if pd.isna(parsed):
        return None
    return parsed.date()


def _num(value: object) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if math.isnan(number):
        return None
    return number
