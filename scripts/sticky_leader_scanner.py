#!/usr/bin/env python3
"""Email the sticky-leader buys and sells after a new month-end bar.

Runs quietly when that month was already mailed. Schedule it for the evening:
the order is for the next month's open, and an open that has already passed
is not chased.

Mail is sent with Resend. The project ``.env`` file supplies:

    RESEND_API_KEY
    RESEND_FROM_EMAIL
    RESEND_FROM_NAME
    STOCK_ALERTS_RECIPIENT_EMAIL
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

_REPO = Path(__file__).resolve().parents[1]
_SRC = _REPO / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from quant.config import DATA_DIR  # noqa: E402
from quant.research.sticky_leader_scan import ScanResult, scan_sticky_leader  # noqa: E402

import pandas as pd

PANEL = _REPO / "data" / "cache" / "full_universe_monthly.parquet"
STATE = DATA_DIR / "sticky_leader_paper.json"
PLIST_LABEL = "com.quant.sticky-leader-scan"
PLIST_PATH = Path.home() / "Library" / "LaunchAgents" / f"{PLIST_LABEL}.plist"


def _load_state() -> dict:
    if not STATE.is_file():
        return {"holdings": {}, "last_emailed_signal": None}
    return json.loads(STATE.read_text())


def _save_state(state: dict) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state, indent=2))


def _month_after(value: date) -> date:
    year, month = value.year, value.month + 1
    if month == 13:
        year, month = year + 1, 1
    return date(year, month, 1)


def _open_has_passed(signal_month: date, today: date) -> bool:
    """An evening run on or after the entry month has missed that open."""
    return today >= _month_after(signal_month)


def _message(result: ScanResult, holdings: dict[str, float], today: date) -> tuple[str, str]:
    entry = _month_after(result.signal_month)
    owned = {symbol for symbol, weight in holdings.items() if weight > 0}
    targets = {row.symbol: row for row in result.targets}
    sells = sorted(owned - set(targets))
    buys = [row for row in result.targets if row.symbol not in owned]
    holds = [row for row in result.targets if row.symbol in owned]
    missed = _open_has_passed(result.signal_month, today)
    if missed:
        subject = f"Sticky leader {entry:%B %Y} open has passed"
    elif not result.gate_on:
        subject = f"Sticky leader: sell into cash at the {entry:%B %Y} open"
    elif not owned:
        subject = f"Sticky leader: buy at the {entry:%B %Y} open"
    else:
        subject = f"Sticky leader: {len(buys)} buy, {len(sells)} sell, {entry:%B %Y} open"

    lines = [
        f"Signal month: {result.signal_month:%B %Y}",
        f"NIFTYBEES close {result.benchmark_close:.2f}, 12-month average {result.benchmark_average:.2f}.",
        f"Gate {'on' if result.gate_on else 'off'}.",
        "",
    ]
    if missed:
        lines += [
            f"The {entry:%B %Y} open has already passed. Do not chase these names.",
            "Stay with the current paper book. The next list is written after this month closes.",
            "",
        ]
    elif not result.gate_on:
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


def _install() -> None:
    python = _REPO / ".venv" / "bin" / "python"
    script = Path(__file__).resolve()
    log_dir = DATA_DIR / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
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
  <dict>
    <key>Hour</key>
    <integer>18</integer>
    <key>Minute</key>
    <integer>40</integer>
  </dict>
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
    print(f"Scheduled every day at 18:40. Agent: {PLIST_PATH}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--install", action="store_true", help="Run every evening via launchd")
    parser.add_argument("--dry-run", action="store_true", help="Print the email and do not send or save")
    parser.add_argument("--today", type=date.fromisoformat, default=date.today())
    args = parser.parse_args()
    if args.install:
        _install()
        return
    if not PANEL.is_file():
        raise SystemExit(f"Monthly panel not found: {PANEL}")

    panel = pd.read_parquet(PANEL)
    state = _load_state()
    holdings = {str(k): float(v) for k, v in state.get("holdings", {}).items()}
    result = scan_sticky_leader(panel, holdings)
    signal = result.signal_month.isoformat()
    if state.get("last_emailed_signal") == signal and not args.dry_run:
        print(f"Already emailed {signal}.")
        return

    subject, body = _message(result, holdings, args.today)
    print(subject)
    print(body)
    if args.dry_run:
        return
    _send(subject, body)
    if _open_has_passed(result.signal_month, args.today):
        state["holdings"] = holdings
    else:
        state["holdings"] = {row.symbol: row.weight for row in result.targets}
    state["last_emailed_signal"] = signal
    _save_state(state)


if __name__ == "__main__":
    main()
