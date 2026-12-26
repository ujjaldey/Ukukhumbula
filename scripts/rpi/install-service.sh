#!/usr/bin/env bash
# Runs ON the Raspberry Pi. Renders deploy/memorias3.service for this checkout and
# user, installs it to /etc/systemd/system, enables it at boot, and (re)starts it.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
TEMPLATE="$ROOT/deploy/memorias3.service"
UNIT="/etc/systemd/system/memorias3.service"
RUN_USER="$(id -un)"

if [[ ! -x "$ROOT/scripts/rpi/run.sh" ]]; then
  echo "Missing $ROOT/scripts/rpi/run.sh. Run 'make deploy' first." >&2
  exit 1
fi
chmod +x "$ROOT/scripts/rpi/run.sh" "$ROOT/scripts/rpi/bootstrap.sh" 2>/dev/null || true

# Remove legacy drop-in that restricted capabilities (blocked sudo/restart).
sudo rm -f "/etc/systemd/system/memorias3.service.d/port80.conf"
rendered="$(sed -e "s|__USER__|$RUN_USER|g" -e "s|__DIR__|$ROOT|g" "$TEMPLATE")"
printf '%s\n' "$rendered" | sudo tee "$UNIT" >/dev/null

sudo systemctl daemon-reload
sudo systemctl enable memorias3.service
sudo systemctl restart memorias3.service

echo "--> Service installed and started as user '$RUN_USER'."
echo "    Logs: ./scripts/remote.sh logs   (or: journalctl -u memorias3 -f)"
