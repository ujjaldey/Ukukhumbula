#!/usr/bin/env bash
# Upload/convert photos into the slideshow `photos/` folder (run on the Pi or locally).
# Usage: bash scripts/rpi/upload-photos.sh /path/to/photo-or-folder [options]
# Options: --brightness F --contrast F --sharpness F --saturation F
#          --recursive --overwrite --config PATH
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
exec "$ROOT/scripts/rpi/python.sh" -m ukukhumbula.upload "$@"
