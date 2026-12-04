"""Sticky-leader mail fires weekly, at month-end, and before the next open."""

from __future__ import annotations

from datetime import date, time

from quant.research.sticky_leader_schedule import (
    DATA_READY,
    MARKET_OPEN,
    WEEKLY_AT,
    choose_slot,
    entry_open_passed,
    first_session,
    last_session,
    launchd_intervals,
    week_token,
)

NOV = date(2026, 11, 1)


def test_first_and_last_sessions_skip_weekends_and_the_2026_holiday_list():
    assert first_session(date(2026, 12, 1)) == date(2026, 12, 1)
    assert first_session(date(2026, 11, 1)) == date(2026, 11, 2)
    assert first_session(date(2026, 5, 1)) == date(2026, 5, 4)
    assert first_session(date(2027, 1, 1)) == date(2027, 1, 1)
    assert last_session(2026, 11) == date(2026, 11, 30)
    assert last_session(2026, 3) == date(2026, 3, 30)
    assert last_session(2026, 12) == date(2026, 12, 31)


def test_a_friday_evening_after_the_open_sends_nothing():
    assert choose_slot(NOV, date(2026, 12, 4), time(18, 40), {}) is None


def test_sunday_evening_is_the_weekly_note():
    sunday = date(2026, 12, 6)
    assert choose_slot(NOV, sunday, WEEKLY_AT, {}) == "weekly"
    sent = {"weekly": week_token(sunday)}
    assert choose_slot(NOV, sunday, time(18, 40), sent) is None


def test_month_end_mail_waits_until_1840_on_the_last_session_and_sends_once():
    assert choose_slot(NOV, date(2026, 11, 30), time(18, 39), {}) is None
    assert choose_slot(NOV, date(2026, 11, 30), DATA_READY, {}) == "month_end"
    assert choose_slot(NOV, date(2026, 11, 30), DATA_READY, {"month_end": "2026-11-01"}) is None
    assert not entry_open_passed(date(2026, 12, 1), date(2026, 11, 30), DATA_READY)


def test_pre_open_mail_is_before_0915_and_not_on_the_morning_after():
    assert choose_slot(NOV, date(2026, 12, 1), time(8, 30), {}) == "month_start"
    assert choose_slot(NOV, date(2026, 12, 1), MARKET_OPEN, {}) is None
    assert choose_slot(NOV, date(2026, 12, 2), time(8, 30), {}) is None


def test_a_holiday_weekend_still_gets_one_mail_before_the_real_open():
    april = date(2026, 4, 1)
    assert choose_slot(april, date(2026, 5, 1), time(8, 30), {}) == "month_start"
    assert choose_slot(april, date(2026, 5, 4), time(8, 30), {}) == "month_start"
    assert choose_slot(april, date(2026, 5, 4), time(8, 30), {"month_start": "2026-05-01"}) is None
    assert choose_slot(april, date(2026, 5, 4), MARKET_OPEN, {}) is None


def test_december_close_and_the_january_open_are_both_mailed():
    december = date(2026, 12, 1)
    assert choose_slot(december, date(2026, 12, 25), DATA_READY, {}) is None
    assert choose_slot(december, date(2026, 12, 31), DATA_READY, {}) == "month_end"
    assert choose_slot(december, date(2027, 1, 1), time(8, 30), {}) == "month_start"


def test_the_launchd_calendar_is_not_every_day():
    slots = launchd_intervals()
    assert {"Hour": 18, "Minute": 40} not in slots
    assert {"Day": 1, "Hour": 8, "Minute": 30} in slots
    assert {"Day": 7, "Hour": 8, "Minute": 30} in slots
    assert {"Day": 24, "Hour": 18, "Minute": 40} in slots
    assert {"Day": 31, "Hour": 18, "Minute": 40} in slots
    assert {"Weekday": 0, "Hour": 17, "Minute": 30} in slots
    assert all("Day" in slot or "Weekday" in slot for slot in slots)
