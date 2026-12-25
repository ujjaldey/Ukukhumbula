#!/usr/bin/env bash
# Runs the Pi's Python interpreter with the project's src/ and local .deps/ on
# PYTHONPATH. Uses the project virtualenv if present, otherwise system python3.
#   ./scripts/rpi/python.sh --version
#   ./scripts/rpi/python.sh -c 'import sys; print(sys.version)'
#   ./scripts/rpi/python.sh some_script.py
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
# shellcheck source=scripts/rpi/env.sh
source "$ROOT/scripts/rpi/env.sh"
exec "$PYTHON" "$@"
