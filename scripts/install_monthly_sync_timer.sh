#!/usr/bin/env bash
# Run the missing-month sync once a month on the VM.
#
# 13:30 UTC is 19:00 IST on the 1st, after the previous month's last session.
# Persistent=true runs a missed 1st at the next boot.
#
# Usage (on the VM):
#   sudo ./scripts/install_monthly_sync_timer.sh

set -euo pipefail

SERVICE_NAME="quant-monthly-sync"
PROJECT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TARGET_USER="${QUANT_USER:-pratik}"
VENV_DIR="${VENV_DIR:-${PROJECT_ROOT}/.venv}"
QUANT_DATA_DIR="${QUANT_DATA_DIR:-/home/pratik/data/quant_ai}"

if [[ "$(id -u)" -ne 0 ]]; then
  echo "Run with sudo: sudo $0" >&2
  exit 1
fi

if [[ ! -x "${VENV_DIR}/bin/python" ]]; then
  echo "Missing venv at ${VENV_DIR}/bin/python" >&2
  exit 1
fi

if ! id "${TARGET_USER}" &>/dev/null; then
  echo "User ${TARGET_USER} does not exist" >&2
  exit 1
fi

chmod 755 "${PROJECT_ROOT}/scripts/sync_monthly_cache.sh"

cat > "/etc/systemd/system/${SERVICE_NAME}.service" <<EOF
[Unit]
Description=Sync missing Upstox monthly bars and rebuild the research panel
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
User=${TARGET_USER}
Group=${TARGET_USER}
WorkingDirectory=${PROJECT_ROOT}
Environment=PATH=${VENV_DIR}/bin:/usr/bin
Environment=VIRTUAL_ENV=${VENV_DIR}
Environment=PYTHONPATH=${PROJECT_ROOT}/src
Environment=QUANT_PROJECT_ROOT=${PROJECT_ROOT}
Environment=QUANT_DATA_DIR=${QUANT_DATA_DIR}
ExecStart=${PROJECT_ROOT}/scripts/sync_monthly_cache.sh
TimeoutStartSec=6h
EOF

cat > "/etc/systemd/system/${SERVICE_NAME}.timer" <<EOF
[Unit]
Description=Monthly catch-up for Upstox month bars

[Timer]
OnCalendar=*-*-01 13:30:00 UTC
Persistent=true
Unit=${SERVICE_NAME}.service

[Install]
WantedBy=timers.target
EOF

systemctl daemon-reload
systemctl enable --now "${SERVICE_NAME}.timer"

echo
echo "Installed ${SERVICE_NAME}.timer"
echo "  When:  13:30 UTC on the 1st (19:00 IST)"
echo "  Cache: ${QUANT_DATA_DIR}"
echo "  Panel: ${PROJECT_ROOT}/data/cache/full_universe_monthly.parquet"
systemctl list-timers "${SERVICE_NAME}.timer" --no-pager
