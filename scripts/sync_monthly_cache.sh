#!/usr/bin/env bash
# Fill monthly bars that are not on disk yet, then rebuild the research panel.
#
# A month already stored is left alone. The window is the last two calendar
# months, so a run that was missed is still picked up the next time.
# The open month is not requested: its last day is still ahead of today.

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PY="${ROOT}/.venv/bin/python"
export PYTHONPATH="${ROOT}/src"
export QUANT_PROJECT_ROOT="${ROOT}"

START="$("$PY" -c '
from datetime import date
today = date.today()
month = today.month - 2
year = today.year
while month <= 0:
    month += 12
    year -= 1
print(date(year, month, 1).isoformat())
')"

echo "Monthly sync from ${START} through today. Stored months are skipped."
"$PY" "${ROOT}/scripts/sync_upstox_nse_daily.py" \
  --interval month \
  --no-materialize \
  --quiet-plan \
  --start "$START"
"$PY" "${ROOT}/scripts/build_monthly_panel.py"
