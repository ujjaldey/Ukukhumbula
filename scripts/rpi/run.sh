#!/usr/bin/env bash
# Runs the app (`python -m ukukhumbula`) on the Pi with whichever interpreter is
# available: the project virtualenv if it exists, otherwise system python3.
# All arguments are forwarded to the app (default: prints "Hello, World!" and
# where it ran, streaming the output back to the Mac).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
exec "$ROOT/scripts/rpi/python.sh" -m ukukhumbula "$@"
