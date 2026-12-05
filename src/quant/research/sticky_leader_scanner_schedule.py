"""When the sticky-leader scanner should email (not how often launchd runs)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from enum import Enum

# First calendar days of the month: reminder before the monthly open.
MONTH_BEGIN_DAYS = frozenset({1, 2, 3})

# At most one routine email in this many days (month-end / month-begin bypass).
WEEKLY_MIN_DAYS = 7


class EmailKind(str, Enum):
    MONTH_END = "month_end"
    MONTH_BEGIN = "month_begin"
    WEEKLY = "weekly"


@dataclass(frozen=True)
class EmailDecision:
    send: bool
    kind: EmailKind | None = None
    reason: str = ""


def decide_email_send(
    today: date,
    *,
    signal_iso: str,
    last_emailed_signal: str | None,
    last_emailed_at: date | None,
    last_month_begin_email: str | None,
) -> EmailDecision:
    """Return whether to send mail on ``today``.

    Mandatory:
    - New month-end bar in the panel (``signal_iso`` changed).
    - Once per calendar month on days 1–3 (before the monthly open).

    Otherwise at most one email every ``WEEKLY_MIN_DAYS`` days.
    """
    if last_emailed_signal != signal_iso:
        return EmailDecision(True, EmailKind.MONTH_END, "new monthly signal bar")

    month_key = f"{today.year}-{today.month:02d}"
    if today.day in MONTH_BEGIN_DAYS and last_month_begin_email != month_key:
        return EmailDecision(True, EmailKind.MONTH_BEGIN, "month-start reminder")

    if last_emailed_at is None:
        return EmailDecision(False, None, "signal already mailed; no weekly anchor date")

    days_since = (today - last_emailed_at).days
    if days_since >= WEEKLY_MIN_DAYS:
        return EmailDecision(
            True,
            EmailKind.WEEKLY,
            f"{days_since} days since last email",
        )

    remaining = WEEKLY_MIN_DAYS - days_since
    return EmailDecision(False, None, f"wait {remaining} more day(s) for weekly email")


def parse_optional_date(value: object) -> date | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    return date.fromisoformat(text[:10])