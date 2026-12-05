from datetime import date

from quant.research.sticky_leader_scanner_schedule import EmailKind, decide_email_send


def test_month_end_mandatory_on_new_signal():
    decision = decide_email_send(
        date(2026, 12, 4),
        signal_iso="2026-11-01",
        last_emailed_signal="2026-10-01",
        last_emailed_at=date(2026, 11, 2),
        last_month_begin_email="2026-11",
    )
    assert decision.send is True
    assert decision.kind is EmailKind.MONTH_END


def test_no_daily_spam_same_signal():
    decision = decide_email_send(
        date(2026, 12, 4),
        signal_iso="2026-11-01",
        last_emailed_signal="2026-11-01",
        last_emailed_at=date(2026, 12, 3),
        last_month_begin_email="2026-12",
    )
    assert decision.send is False


def test_month_begin_mandatory_once_per_month():
    decision = decide_email_send(
        date(2026, 12, 2),
        signal_iso="2026-11-01",
        last_emailed_signal="2026-11-01",
        last_emailed_at=date(2026, 11, 5),
        last_month_begin_email=None,
    )
    assert decision.send is True
    assert decision.kind is EmailKind.MONTH_BEGIN


def test_weekly_after_seven_days():
    decision = decide_email_send(
        date(2026, 12, 10),
        signal_iso="2026-11-01",
        last_emailed_signal="2026-11-01",
        last_emailed_at=date(2026, 12, 1),
        last_month_begin_email="2026-12",
    )
    assert decision.send is True
    assert decision.kind is EmailKind.WEEKLY