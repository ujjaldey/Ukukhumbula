#!/usr/bin/env bash
# Sync the project from this Mac to the Raspberry Pi over SSH, then prepare the
# Pi's virtualenv. Safe to run repeatedly: only changed files are transferred and
# the Pi-side bootstrap is idempotent.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if [[ -f deploy.conf ]]; then
  set -a
  # shellcheck disable=SC1091
  source deploy.conf
  set +a
fi

: "${RPI_HOST:?Set RPI_HOST in deploy.conf (copy deploy.conf.example and edit it)}"
: "${RPI_USER:?Set RPI_USER in deploy.conf (copy deploy.conf.example and edit it)}"
RPI_PORT="${RPI_PORT:-22}"
RPI_DIR="${RPI_DIR:-ukukhumbula}"

SSH_OPTS=(
  -p "$RPI_PORT"
  -o ControlMaster=auto
  -o "ControlPath=$HOME/.ssh/cm-%r@%h:%p"
  -o ControlPersist=60
)
TARGET="$RPI_USER@$RPI_HOST"

# Caches are excluded from rsync, so remove stale __pycache__ dirs on the Pi first;
# otherwise rsync cannot delete a renamed/removed package directory that contains them.
ssh "${SSH_OPTS[@]}" "$TARGET" \
  "cd '$RPI_DIR' 2>/dev/null && find . -path ./.venv -prune -o -type d -name __pycache__ -prune -exec rm -rf {} + || true"

echo "==> Syncing $ROOT -> $TARGET:$RPI_DIR"
# Note: remote paths without a leading "/" are relative to the remote home dir.
rsync -az --delete \
  -e "ssh ${SSH_OPTS[*]}" \
  --exclude '.venv/' \
  --exclude '.deps/' \
  --exclude 'venv/' \
  --exclude '__pycache__/' \
  --exclude '*.py[cod]' \
  --exclude '*.egg-info/' \
  --exclude 'build/' \
  --exclude 'dist/' \
  --exclude '.git/' \
  --exclude '.github/' \
  --exclude '.idea/' \
  --exclude '.pytest_cache/' \
  --exclude '.ruff_cache/' \
  --exclude '.mypy_cache/' \
  --exclude '.DS_Store' \
  --exclude 'tests/' \
  --exclude 'deploy.conf' \
  --exclude '.env' \
  --exclude '.env.*' \
  --exclude 'logs/' \
  --exclude 'data/' \
  --exclude 'photos/' \
  "$ROOT/" "$TARGET:$RPI_DIR/"

echo "==> Preparing the virtualenv on the Pi"
ssh "${SSH_OPTS[@]}" "$TARGET" "cd '$RPI_DIR' && bash scripts/rpi/bootstrap.sh"

echo "==> Deployed. Next: 'make run' (foreground) or 'make service-install' (systemd)."
