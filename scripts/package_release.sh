#!/usr/bin/env bash
# Build the Python wheel and the downloadable Raspberry Pi zip package.
# Optional RELEASE_VERSION overrides the wheel/project version (used by release CI,
# e.g. RELEASE_VERSION=0.0.20 from the semantic version action).
# Output: dist/ukukhumbula-<version>-py3-none-any.whl and
#         dist/memorias3-<version>-rpi.zip (memorias3-installer + wheel + config + CLI + guide).
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
rm -rf dist

RELEASE_VERSION="${RELEASE_VERSION:-${VERSION:-}}"
BUILD_ROOT="$ROOT"
TMP_BUILD=""
cleanup() {
  if [[ -n "$TMP_BUILD" && -d "$TMP_BUILD" ]]; then
    rm -rf "$TMP_BUILD"
  fi
}
trap cleanup EXIT
if [[ -n "$RELEASE_VERSION" ]]; then
  if [[ ! "$RELEASE_VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+([.-][A-Za-z0-9.]+)?$ ]]; then
    echo "ERROR: invalid RELEASE_VERSION '$RELEASE_VERSION' (expected e.g. 0.0.20)" >&2
    exit 2
  fi
  echo "==> Building release version $RELEASE_VERSION"
  TMP_BUILD="$(mktemp -d)"
  cp "$ROOT/pyproject.toml" "$ROOT/README.md" "$ROOT/LICENSE" "$TMP_BUILD/"
  cp -R "$ROOT/src" "$ROOT/assets" "$TMP_BUILD/"
  python3 - "$TMP_BUILD/pyproject.toml" "$RELEASE_VERSION" <<'PY'
import re
import sys

path, version = sys.argv[1], sys.argv[2]
text = open(path, encoding="utf-8").read()
text, count = re.subn(r'(?m)^version = "[^"]*"$', f'version = "{version}"', text, count=1)
if count != 1:
    raise SystemExit(f"could not set version in {path}")
open(path, "w", encoding="utf-8").write(text)
PY
  BUILD_ROOT="$TMP_BUILD"
fi

(cd "$BUILD_ROOT" && uv build --wheel --out-dir "$ROOT/dist")
cd "$ROOT"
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
cp "$ROOT/packaging/memorias3-installer" "$STAGE/memorias3-installer"
cp "$ROOT/packaging/memorias3" "$STAGE/memorias3"
cp "$ROOT/config.ini" "$STAGE/config.ini"
cp "$ROOT/USER_GUIDE.md" "$STAGE/README.md"
cp "$ROOT/LICENSE" "$STAGE/LICENSE"
mkdir -p "$STAGE/scripts"
cp "$ROOT/packaging/memorias3-installer" "$STAGE/scripts/memorias3-installer"
cp "$ROOT/packaging/scripts/memorias3-uploader" "$STAGE/scripts/memorias3-uploader"
cp "$ROOT/packaging/scripts/memorias3-uninstaller" "$STAGE/scripts/memorias3-uninstaller"
chmod +x "$STAGE/memorias3-installer" "$STAGE/memorias3" \
  "$STAGE/scripts/memorias3-installer" "$STAGE/scripts/memorias3-uploader" \
  "$STAGE/scripts/memorias3-uninstaller"
ZIP="$ROOT/dist/memorias3-${VERSION}-rpi.zip"
(cd "$STAGE" && zip -qr "$ZIP" .)
rm -rf "$STAGE"
echo "--> Built wheel: $WHEEL"
echo "--> Built Raspberry Pi package: $ZIP"
