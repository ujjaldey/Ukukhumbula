#!/usr/bin/env bash
# Build the Python wheel and the downloadable Raspberry Pi zip package.
# Output: dist/ukukhumbula-<version>-py3-none-any.whl and
#         dist/memorias3-<version>-rpi.zip (install.sh + wheel + config + CLI).
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
rm -rf dist
uv build --wheel --out-dir "$ROOT/dist"
WHEEL="$(find "$ROOT/dist" -maxdepth 1 -name 'ukukhumbula-*.whl' -print -quit)"
if [[ -z "$WHEEL" || ! -f "$WHEEL" ]]; then
  echo "ERROR: wheel was not built" >&2
  exit 1
fi
VERSION="$(basename "$WHEEL" | sed -E 's/^ukukhumbula-([^-]+)-.*/\1/')"
STAGE="$ROOT/dist/memorias3-rpi"
rm -rf "$STAGE"
mkdir -p "$STAGE/wheel"
cp "$WHEEL" "$STAGE/wheel/"
cp "$ROOT/packaging/install.sh" "$STAGE/install.sh"
cp "$ROOT/packaging/memorias3" "$STAGE/memorias3"
cp "$ROOT/config.ini" "$STAGE/config.ini"
chmod +x "$STAGE/install.sh" "$STAGE/memorias3"
cat > "$STAGE/README.txt" <<'TXT'
Memorias3 (Ukukhumbula) - Raspberry Pi package

1. Extract this zip on your Raspberry Pi:
     unzip memorias3-*-rpi.zip -d memorias3
     cd memorias3
2. Run the installer:
     bash install.sh
   Choose your Waveshare e-Paper display type when prompted.
3. The installer installs dependencies, enables the memorias3 service at boot,
   and starts it.
4. Manage the service:
     memorias3 start | stop | restart | status | logs
TXT
ZIP="$ROOT/dist/memorias3-${VERSION}-rpi.zip"
(cd "$STAGE" && zip -qr "$ZIP" .)
rm -rf "$STAGE"
echo "--> Built wheel: $WHEEL"
echo "--> Built Raspberry Pi package: $ZIP"
