#!/usr/bin/env bash
# Runs ON the Raspberry Pi. Installs the dependencies for the Waveshare 5.65inch
# e-Paper Module (F) and verifies the driver imports with the project's Python.
# Idempotent: safe to run repeatedly. System packages use apt + sudo; the
# Waveshare driver is installed into the project-local .deps/ folder (no sudo).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
# shellcheck source=scripts/rpi/env.sh
source "$ROOT/scripts/rpi/env.sh"

# Pinned Waveshare e-Paper repository commit (RaspberryPi_JetsonNano/python library).
WAVESHARE_EPD_REF="${WAVESHARE_EPD_REF:-d28b3c4cfc78eef1c6cd6e6e3013654e449d2864}"
WAVESHARE_EPD_SRC="git+https://github.com/waveshare/e-Paper.git@${WAVESHARE_EPD_REF}#subdirectory=RaspberryPi_JetsonNano/python"
DEPS_DIR="$ROOT/.deps"

# module:apt-package pairs checked with the project's Python interpreter.
REQUIRED_MODULES=(
  "PIL:python3-pil"
  "numpy:python3-numpy"
  "spidev:python3-spidev"
  "gpiozero:python3-gpiozero"
)

echo "==> Checking system dependencies on $(hostname) with $PYTHON ($("$PYTHON" --version 2>&1))"

missing=()
for entry in "${REQUIRED_MODULES[@]}"; do
  module="${entry%%:*}"
  if ! "$PYTHON" -c "import $module" >/dev/null 2>&1; then
    missing+=("${entry#*:}")
  fi
done
if ! "$PYTHON" -m pip --version >/dev/null 2>&1; then
  missing+=("python3-pip")
fi

if ((${#missing[@]} > 0)); then
  echo "--> Installing missing apt packages: ${missing[*]} (sudo may ask for your password)"
  sudo apt-get update -qq
  sudo apt-get install -y -qq "${missing[@]}"
fi

if ! command -v git >/dev/null 2>&1; then
  echo "--> Installing git (needed to fetch the Waveshare driver; sudo may ask for your password)"
  sudo apt-get update -qq
  sudo apt-get install -y -qq git
fi

if [[ ! -e /dev/spidev0.0 ]]; then
  echo "ERROR: /dev/spidev0.0 not found - SPI is not enabled." >&2
  echo "       Enable it via 'sudo raspi-config' (Interface Options -> SPI -> Yes), reboot, retry." >&2
  exit 1
fi

groups=" $(id -nG) "
if [[ "$groups" != *" spi "* || "$groups" != *" gpio "* ]]; then
  echo "WARNING: user $(id -un) is not in both 'spi' and 'gpio' groups." >&2
  echo "         Run: sudo usermod -aG spi,gpio $(id -un)   then reconnect." >&2
fi

echo "==> Installing Waveshare e-Paper driver into $DEPS_DIR (ref ${WAVESHARE_EPD_REF:0:12})"
tmp_dir="$ROOT/.deps.tmp.$$"
rm -rf "$tmp_dir"
trap 'rm -rf "$tmp_dir"' EXIT

PIP_DISABLE_PIP_VERSION_CHECK=1 "$PYTHON" -m pip install \
  --quiet --no-cache-dir --no-deps --target "$tmp_dir" "$WAVESHARE_EPD_SRC"

rm -rf "$DEPS_DIR"
mv "$tmp_dir" "$DEPS_DIR"
trap - EXIT

echo "==> Verifying imports and driver constants"
"$PYTHON" - <<'PY'
import importlib.metadata as metadata

from waveshare_epd import epd5in65f

panel = epd5in65f.EPD()
if (panel.width, panel.height) != (600, 448):
    raise SystemExit(f"unexpected panel size: {panel.width}x{panel.height}")
versions = []
for name in ("pillow", "numpy", "spidev", "gpiozero"):
    try:
        versions.append(f"{name} {metadata.version(name)}")
    except metadata.PackageNotFoundError:
        versions.append(name)
print(f"--> epd5in65f ready: {panel.width}x{panel.height}, 7 colours")
print("--> " + ", ".join(versions))
PY

echo "==> Dependencies installed cleanly."
