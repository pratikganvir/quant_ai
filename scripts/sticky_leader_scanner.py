#!/usr/bin/env python3
"""Email the sticky-leader list on three clocks, India time.

The book changes once a month. Mail follows that, not the calendar day.

* Sunday 17:30 IST: a status note. No order.
* 18:40 IST on the 24th–31st: one trade list after the month's last cash
  session, once that month is in the panel and before the next open.
* 08:30 IST on the 1st–7th: one trade list before 09:15 IST on the first
  cash session of the new month.

A run that is not one of those sends nothing. The state file lives beside
the panel, under this repo's ``data`` directory. An earlier job wrote the
"already mailed" flag under ``/home/pratik``, which this Mac cannot create,
so the evening run mailed again every day.

Mail is sent with Resend. The project ``.env`` file supplies:

    RESEND_API_KEY
    RESEND_FROM_EMAIL
    RESEND_FROM_NAME
    STOCK_ALERTS_RECIPIENT_EMAIL
"""

from __future__ import annotations

import argparse
import fcntl
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

_REPO = Path(__file__).resolve().parents[1]
_SRC = _REPO / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from quant.research.sticky_leader_scan import ScanResult, scan_sticky_leader  # noqa: E402
from quant.research.sticky_leader_schedule import (  # noqa: E402
    IST,
    choose_slot,
    entry_open_passed,
    first_session,
    last_session,
    launchd_intervals,
    month_after,
    month_end_ready,
    slot_token,
)

import pandas as pd

PANEL = _REPO / "data" / "cache" / "full_universe_monthly.parquet"
STATE = _REPO / "data" / "sticky_leader_paper.json"
PLIST_LABEL = "com.quant.sticky-leader-scan"
PLIST_PATH = Path.home() / "Library" / "LaunchAgents" / f"{PLIST_LABEL}.plist"


def _load_state() -> dict:
    if not STATE.is_file():
        return {"holdings": {}, "sent": {}}
    state = json.loads(STATE.read_text())
    state.setdefault("holdings", {})
    state.setdefault("sent", {})
    return state


def _save_state(state: dict) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state, indent=2) + "\n")


def _clock(value: str | None) -> datetime:
    if value is None:
        return datetime.now(IST)
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=IST)
    return parsed.astimezone(IST)


def _message(result: ScanResult, holdings: dict[str, float], moment: datetime, slot: str) -> tuple[str, str]:
    today = moment.date()
    now = moment.time().replace(tzinfo=None)
    entry = month_after(result.signal_month)
    first = first_session(entry)
    owned = {symbol for symbol, weight in holdings.items() if weight > 0}
    targets = {row.symbol: row for row in result.targets}
    sells = sorted(owned - set(targets))
    buys = [row for row in result.targets if row.symbol not in owned]
    holds = [row for row in result.targets if row.symbol in owned]
    when = f"{first.strftime('%A')} {first.day} {first:%B %Y}"

    if slot == "weekly":
        subject = f"Sticky leader week of {today.day} {today:%B %Y}"
        lines = [
            f"Signal month in the panel: {result.signal_month:%B %Y}.",
            f"NIFTYBEES close {result.benchmark_close:.2f}, 12-month average {result.benchmark_average:.2f}.",
            f"Gate {'on' if result.gate_on else 'off'}.",
            "",
        ]
        if entry_open_passed(entry, today, now):
            last = last_session(today.year, today.month)
            lines.append(
                f"The {entry:%B %Y} open has passed. Stay with the paper book. "
                f"The next trade list is at 18:40 IST after the last {today:%B} session "
                f"({last.strftime('%A')} {last.day} {last:%B}), once that month is in the panel, "
                "and again at 08:30 IST before the following open."
            )
        elif month_end_ready(result.signal_month, today, now):
            lines.append(
                f"The {entry:%B %Y} trade list is for the open on {when}, before 9:15 IST. "
                "That list is the month-end mail and the pre-open mail."
            )
        else:
            last = last_session(result.signal_month.year, result.signal_month.month)
            lines.append(
                f"{result.signal_month:%B} is not closed for the trade list yet. "
                f"The last cash session is {last.strftime('%A')} {last.day} {last:%B}. "
                "The list goes out at 18:40 IST after that session's data is in the panel."
            )
        lines.append("")
        if not owned:
            lines.append("Paper book is in cash.")
        else:
            lines.append("Paper book")
            lines.extend(f"  {symbol}" for symbol in sorted(owned))
        lines += ["", "Status only. This email does not place an order."]
        return subject, "\n".join(lines)

    if slot == "month_start":
        subject = (
            f"Sticky leader: sell into cash before the {entry:%B %Y} open"
            if not result.gate_on
            else f"Sticky leader: {entry:%B %Y} open is {when}, 9:15 IST"
        )
        lead = f"The cash market opens at 9:15 IST on {when}."
    else:
        subject = (
            f"Sticky leader: sell into cash at the {entry:%B %Y} open"
            if not result.gate_on
            else f"Sticky leader: trade at the {entry:%B %Y} open"
        )
        lead = (
            f"{result.signal_month:%B %Y} is in the panel. "
            f"Trade at the open on {when}, before 9:15 IST."
        )

    lines = [
        f"Signal month: {result.signal_month:%B %Y}",
        f"NIFTYBEES close {result.benchmark_close:.2f}, 12-month average {result.benchmark_average:.2f}.",
        f"Gate {'on' if result.gate_on else 'off'}.",
        "",
        lead,
        "",
    ]
    if not result.gate_on:
        lines += [f"Sell everything at the {entry:%B %Y} open and stay in cash.", ""]
    else:
        lines += [f"Trade at the {entry:%B %Y} open. Round shares down.", ""]

    def line(prefix: str, row) -> str:
        return (
            f"{prefix} {row.symbol}: weight {row.weight:.1%}, "
            f"rank {row.rank:+.1%}, close {row.close:.2f}, own 10-month average {row.average:.2f}"
        )

    if sells:
        lines.append("Exit")
        lines.extend(f"  sell {symbol}" for symbol in sells)
    if buys:
        lines.append("Enter")
        lines.extend(line("  buy", row) for row in buys)
    if holds:
        lines.append("Keep")
        lines.extend(line("  hold", row) for row in holds)
    if not sells and not buys and not holds:
        lines.append("No names. The account stays in cash.")
    lines += ["", "Paper book. This email does not place an order."]
    return subject, "\n".join(lines)


def _send(subject: str, body: str) -> None:
    api_key = os.getenv("RESEND_API_KEY", "")
    from_email = os.getenv("RESEND_FROM_EMAIL", "")
    from_name = os.getenv("RESEND_FROM_NAME", "").strip()
    recipient = os.getenv("STOCK_ALERTS_RECIPIENT_EMAIL", "")
    if not api_key or not from_email or not recipient:
        raise RuntimeError(
            "Set RESEND_API_KEY, RESEND_FROM_EMAIL, and STOCK_ALERTS_RECIPIENT_EMAIL in .env."
        )
    sender = f"{from_name} <{from_email}>" if from_name else from_email
    payload = json.dumps(
        {"from": sender, "to": [recipient], "subject": subject, "text": body}
    ).encode()
    request = urllib.request.Request(
        "https://api.resend.com/emails",
        data=payload,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "User-Agent": "sticky-leader-scanner",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            json.loads(response.read().decode())
    except urllib.error.HTTPError as error:
        detail = error.read().decode(errors="replace")
        raise RuntimeError(f"Resend rejected the email ({error.code}). {detail}") from error


def _interval_xml(item: dict[str, int]) -> str:
    lines = ["    <dict>"]
    for key in ("Month", "Day", "Weekday", "Hour", "Minute"):
        if key in item:
            lines.append(f"      <key>{key}</key>")
            lines.append(f"      <integer>{item[key]}</integer>")
    lines.append("    </dict>")
    return "\n".join(lines)


def _install() -> None:
    python = _REPO / ".venv" / "bin" / "python"
    script = Path(__file__).resolve()
    log_dir = _REPO / "data" / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    intervals = "\n".join(_interval_xml(item) for item in launchd_intervals())
    plist = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>{PLIST_LABEL}</string>
  <key>ProgramArguments</key>
  <array>
    <string>{python}</string>
    <string>{script}</string>
  </array>
  <key>WorkingDirectory</key>
  <string>{_REPO}</string>
  <key>StartCalendarInterval</key>
  <array>
{intervals}
  </array>
  <key>RunAtLoad</key>
  <false/>
  <key>StandardOutPath</key>
  <string>{log_dir / "sticky_leader_scan.out.log"}</string>
  <key>StandardErrorPath</key>
  <string>{log_dir / "sticky_leader_scan.err.log"}</string>
</dict>
</plist>
"""
    PLIST_PATH.parent.mkdir(parents=True, exist_ok=True)
    PLIST_PATH.write_text(plist)
    uid = os.getuid()
    subprocess.run(["launchctl", "bootout", f"gui/{uid}", str(PLIST_PATH)], check=False)
    subprocess.run(["launchctl", "bootstrap", f"gui/{uid}", str(PLIST_PATH)], check=True)
    subprocess.run(["launchctl", "enable", f"gui/{uid}/{PLIST_LABEL}"], check=True)
    print("Sticky leader mail is no longer daily. Times are IST, so the Mac clock must stay on Asia/Kolkata.")
    print("  Weekly status: Sunday 17:30.")
    print("  Month-end list: 18:40 on the 24th–31st, once that month is in the panel and before the next open.")
    print("  Month-start list: 08:30 on the 1st–7th, once, before 09:15 on the first cash session.")
    print(f"Agent: {PLIST_PATH}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--install", action="store_true", help="Install the launchd schedule")
    parser.add_argument("--dry-run", action="store_true", help="Print the email and do not send or save")
    parser.add_argument("--now", help="IST clock for a drill, as YYYY-MM-DDTHH:MM")
    args = parser.parse_args()
    if args.install:
        _install()
        return
    if not PANEL.is_file():
        raise SystemExit(f"Monthly panel not found: {PANEL}")

    STATE.parent.mkdir(parents=True, exist_ok=True)
    with STATE.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        moment = _clock(args.now)
        panel = pd.read_parquet(PANEL)
        state = _load_state()
        holdings = {str(k): float(v) for k, v in state.get("holdings", {}).items()}
        result = scan_sticky_leader(panel, holdings)
        sent = {str(k): str(v) for k, v in state.get("sent", {}).items() if v}
        slot = choose_slot(result.signal_month, moment.date(), moment.time().replace(tzinfo=None), sent)
        if slot is None:
            print(f"{moment:%Y-%m-%d %H:%M} IST: no email.")
            return

        subject, body = _message(result, holdings, moment, slot)
        print(subject)
        print(body)
        if args.dry_run:
            return
        _send(subject, body)
        state["sent"] = sent
        state["sent"][slot] = slot_token(slot, result.signal_month, moment.date())
        state["last_emailed_signal"] = result.signal_month.isoformat()
        if slot in {"month_end", "month_start"} and not entry_open_passed(
            month_after(result.signal_month), moment.date(), moment.time().replace(tzinfo=None)
        ):
            state["holdings"] = {row.symbol: row.weight for row in result.targets}
        _save_state(state)


if __name__ == "__main__":
    main()
