#!/usr/bin/env bash
# Upload/convert photos into the installed Memorias3 photos folder.
# Usage: memorias3-uploader /path/to/photo-or-folder [options]
# Options: --brightness F --contrast F --sharpness F --saturation F
#          --recursive --overwrite --config PATH
set -euo pipefail

INSTALL_DIR="${MEMORIAS3_DIR:-/opt/memorias3}"
PYTHON="$INSTALL_DIR/.venv/bin/python"
if [[ ! -x "$PYTHON" ]]; then
  echo "ERROR: Memorias3 virtualenv not found at $INSTALL_DIR/.venv" >&2
  exit 1
fi
export PYTHONPATH="$INSTALL_DIR/.deps${PYTHONPATH:+:$PYTHONPATH}"
export UKK_CONFIG="${UKK_CONFIG:-$INSTALL_DIR/config.ini}"
exec "$PYTHON" -m ukukhumbula.upload "$@"
