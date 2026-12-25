#!/usr/bin/env bash
# Runs ON the Raspberry Pi. Renders deploy/ukukhumbula.service for this checkout and
# user, installs it to /etc/systemd/system, enables it at boot, and (re)starts it.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
TEMPLATE="$ROOT/deploy/ukukhumbula.service"
UNIT="/etc/systemd/system/ukukhumbula.service"
RUN_USER="$(id -un)"

if [[ ! -x "$ROOT/scripts/rpi/run.sh" ]]; then
  echo "Missing $ROOT/scripts/rpi/run.sh. Run 'make deploy' first." >&2
  exit 1
fi
chmod +x "$ROOT/scripts/rpi/run.sh" "$ROOT/scripts/rpi/bootstrap.sh" 2>/dev/null || true

rendered="$(sed -e "s|__USER__|$RUN_USER|g" -e "s|__DIR__|$ROOT|g" "$TEMPLATE")"
printf '%s\n' "$rendered" | sudo tee "$UNIT" >/dev/null

sudo systemctl daemon-reload
sudo systemctl enable ukukhumbula.service
sudo systemctl restart ukukhumbula.service

echo "--> Service installed and started as user '$RUN_USER'."
echo "    Logs: ./scripts/remote.sh logs   (or: journalctl -u ukukhumbula -f)"
