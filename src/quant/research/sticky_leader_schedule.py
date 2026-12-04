"""When the sticky-leader mail is allowed to go out.

The book trades once a month. Mail is a Sunday note, one list after the
month's last cash session once that month is in the panel, and one list
before the next month's first cash open. A run outside those slots sends
nothing.

Hours are India time. The cash market opens at 09:15 and closes at 15:30.
18:40 is after the close, when the session's data is in. 08:30 is before the
open. The Mac's clock for launchd must be Asia/Kolkata; the decision itself
uses that zone.

Equity cash holidays are the 2026 trading list on the NSE holiday page
(circular NSE/CMTR/71775 of 12 Dec 2025, plus 15 Jan 2026). Weekend occasions
are not listed: Saturday and Sunday are closed. The 2027 circular is not
published, so a 2027 weekday is treated as a session until that list exists.
"""

from __future__ import annotations

from datetime import date, time, timedelta
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
MARKET_OPEN = time(9, 15)
DATA_READY = time(18, 40)
WEEKLY_AT = time(17, 30)
WEEKLY_WEEKDAY = 6  # Monday is 0; Sunday is the weekly note
LAUNCHD_SUNDAY = 0  # launchd Weekday 0 and 7 are Sunday

# NSE equity trading holidays for 2026. Not clearing-only days.
NSE_CASH_HOLIDAYS = frozenset(
    {
        date(2026, 1, 15),
        date(2026, 1, 26),
        date(2026, 3, 3),
        date(2026, 3, 26),
        date(2026, 3, 31),
        date(2026, 4, 3),
        date(2026, 4, 14),
        date(2026, 5, 1),
        date(2026, 5, 28),
        date(2026, 6, 26),
        date(2026, 9, 14),
        date(2026, 10, 2),
        date(2026, 10, 20),
        date(2026, 11, 10),
        date(2026, 11, 24),
        date(2026, 12, 25),
    }
)


def is_cash_session(day: date) -> bool:
    return day.weekday() < 5 and day not in NSE_CASH_HOLIDAYS


def month_after(value: date) -> date:
    year, month = value.year, value.month + 1
    if month == 13:
        year, month = year + 1, 1
    return date(year, month, 1)


def _shift_to_session(day: date, step: int) -> date:
    for _ in range(12):
        if is_cash_session(day):
            return day
        day += timedelta(days=step)
    return day


def first_session(month_start: date) -> date:
    """First cash session on or after the first calendar day of the month."""
    return _shift_to_session(date(month_start.year, month_start.month, 1), 1)


def last_session(year: int, month: int) -> date:
    """Last cash session of the calendar month."""
    if month == 12:
        nxt = date(year + 1, 1, 1)
    else:
        nxt = date(year, month + 1, 1)
    return _shift_to_session(nxt - timedelta(days=1), -1)


def entry_open_passed(entry: date, today: date, now: time) -> bool:
    """True once 09:15 IST has passed on the entry month's first cash session."""
    session = first_session(entry)
    if today < session:
        return False
    if today > session:
        return True
    return now >= MARKET_OPEN


def month_end_ready(signal_month: date, today: date, now: time) -> bool:
    """The signal month's last cash session is over and the clock is past 18:40 IST."""
    ready_day = last_session(signal_month.year, signal_month.month)
    if today < ready_day:
        return False
    if today == ready_day and now < DATA_READY:
        return False
    return True


def week_token(today: date) -> str:
    iso = today.isocalendar()
    return f"{iso.year}-W{iso.week:02d}"


def slot_token(slot: str, signal_month: date, today: date) -> str:
    if slot == "month_end":
        return date(signal_month.year, signal_month.month, 1).isoformat()
    if slot == "month_start":
        return month_after(signal_month).isoformat()
    if slot == "weekly":
        return week_token(today)
    raise ValueError(f"Unknown mail slot: {slot}")


def choose_slot(
    signal_month: date,
    today: date,
    now: time,
    sent: dict[str, str] | None = None,
) -> str | None:
    """Which mail this clock may send, or None.

    ``sent`` maps ``month_end``, ``month_start``, and ``weekly`` to the token
    already mailed. Month-end and the pre-open mail both go out around the
    turn of the month. The Sunday note is the other week.
    """
    done = sent or {}
    signal = date(signal_month.year, signal_month.month, 1)
    entry = month_after(signal)
    open_passed = entry_open_passed(entry, today, now)
    month_end = (
        month_end_ready(signal, today, now)
        and not open_passed
        and now >= DATA_READY
        and done.get("month_end") != signal.isoformat()
    )
    month_start = (
        not open_passed
        and now < MARKET_OPEN
        and today.year == entry.year
        and today.month == entry.month
        and 1 <= today.day <= 7
        and done.get("month_start") != entry.isoformat()
    )
    weekly = (
        today.weekday() == WEEKLY_WEEKDAY
        and now >= WEEKLY_AT
        and done.get("weekly") != week_token(today)
    )
    if month_start:
        return "month_start"
    if month_end:
        return "month_end"
    if weekly:
        return "weekly"
    return None


def launchd_intervals() -> list[dict[str, int]]:
    """Wake the scanner. The process decides whether a mail is due.

    Days 24–31 at 18:40 cover the last cash session, including a holiday on
    the final weekdays. Days 1–7 at 08:30 cover the first session, including
    a holiday weekend at the start of the month. Sunday at 17:30 is the weekly
    note, an hour before the month-end clock so the two jobs do not start together.
    """
    slots: list[dict[str, int]] = []
    for day in range(1, 8):
        slots.append({"Day": day, "Hour": 8, "Minute": 30})
    for day in range(24, 32):
        slots.append({"Day": day, "Hour": DATA_READY.hour, "Minute": DATA_READY.minute})
    slots.append({"Weekday": LAUNCHD_SUNDAY, "Hour": WEEKLY_AT.hour, "Minute": WEEKLY_AT.minute})
    return slots
