#!/usr/bin/env bash
# Runs ON the Raspberry Pi. Installs the dependencies for the Waveshare e-Paper
# panel selected in config.ini and verifies its driver with the project's Python.
# Idempotent and clean: system packages use apt + sudo only if missing; the
# Waveshare driver library goes into the project-local .deps/ folder (no sudo).
# Re-run `make install-deps` after switching [display] in config.ini.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"
# shellcheck source=scripts/rpi/env.sh
source "$ROOT/scripts/rpi/env.sh"

# Pinned Waveshare e-Paper repository commit (RaspberryPi_JetsonNano/python library).
WAVESHARE_EPD_REF="${WAVESHARE_EPD_REF:-d28b3c4cfc78eef1c6cd6e6e3013654e449d2864}"
QRCODE_VERSION="${QRCODE_VERSION:-8.2}"
PILLOW_HEIF_VERSION="${PILLOW_HEIF_VERSION:-1.8.1}"
RAWPY_VERSION="${RAWPY_VERSION:-0.28.0}"
DEPS_DIR="$ROOT/.deps"

# module:apt-package pairs checked with the project's Python interpreter.
REQUIRED_MODULES=(
  "PIL:python3-pil"
  "numpy:python3-numpy"
  "spidev:python3-spidev"
  "gpiozero:python3-gpiozero"
)

ARCH="$("$PYTHON" -c 'import platform; print(platform.machine())')"
case "$ARCH" in
  aarch64|arm64) ;;
  *)
    echo "ERROR: unsupported architecture '$ARCH'. Memorias3 requires Raspberry Pi OS 64-bit (aarch64), including Pi Zero 2 W on 64-bit Raspberry Pi OS." >&2
    exit 1
    ;;
esac

echo "==> Checking system dependencies on $(hostname) ($ARCH 64-bit) with $PYTHON ($("$PYTHON" --version 2>&1))"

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

if ! selected="$("$PYTHON" - <<'PY'
import sys

from ukukhumbula.config import ConfigError, load_config

try:
    display = load_config().display
except ConfigError as exc:
    sys.exit(str(exc))
print(display.driver, display.width, display.height)
PY
)"; then
  echo "ERROR: invalid or missing config.ini on the Pi - fix it and retry." >&2
  exit 1
fi
read -r SELECTED_DRIVER SELECTED_WIDTH SELECTED_HEIGHT <<< "$selected"
echo "==> Selected display from config.ini: $SELECTED_DRIVER (${SELECTED_WIDTH}x${SELECTED_HEIGHT})"

if "$PYTHON" -c "import waveshare_epd.${SELECTED_DRIVER}" >/dev/null 2>&1; then
  echo "--> Waveshare driver library already installed in $DEPS_DIR (skipping download)"
else
  BUNDLED_DIR="$ROOT/packaging/waveshare_epd"
  if [[ -f "$BUNDLED_DIR/${SELECTED_DRIVER}.py" && -f "$BUNDLED_DIR/epdconfig.py" ]]; then
    echo "==> Installing bundled Waveshare driver waveshare_epd.${SELECTED_DRIVER} into $DEPS_DIR"
    mkdir -p "$DEPS_DIR/waveshare_epd"
    cp -f "$BUNDLED_DIR/__init__.py" "$BUNDLED_DIR/epdconfig.py" \
      "$BUNDLED_DIR/${SELECTED_DRIVER}.py" "$DEPS_DIR/waveshare_epd/"
  else
    echo "==> Downloading Waveshare e-Paper driver waveshare_epd.${SELECTED_DRIVER} into $DEPS_DIR (ref ${WAVESHARE_EPD_REF:0:12})"
    "$PYTHON" - "$DEPS_DIR" "$WAVESHARE_EPD_REF" "$SELECTED_DRIVER" <<'PY'
import pathlib
import sys
import time
import urllib.request

deps_dir, ref, driver = sys.argv[1], sys.argv[2], sys.argv[3]
path = "RaspberryPi_JetsonNano/python/lib/waveshare_epd"
bases = [
    f"https://raw.githubusercontent.com/waveshareteam/e-Paper/{ref}/{path}",
    f"https://cdn.jsdelivr.net/gh/waveshareteam/e-Paper@{ref}/{path}",
]
target = pathlib.Path(deps_dir) / "waveshare_epd"
target.mkdir(parents=True, exist_ok=True)
for name in ("__init__.py", "epdconfig.py", f"{driver}.py"):
    print(f"--> fetching waveshare_epd/{name}", flush=True)
    last_error = None
    downloaded = False
    for base in bases:
        for attempt in range(1, 4):
            try:
                with urllib.request.urlopen(f"{base}/{name}", timeout=20) as response:
                    data = response.read()
                target.joinpath(name).write_bytes(data)
                print(f"--> downloaded waveshare_epd/{name}", flush=True)
                downloaded = True
                break
            except Exception as exc:
                last_error = exc
                print(f"--> attempt {attempt} failed: {exc}", flush=True)
                time.sleep(1)
        if downloaded:
            break
    if not downloaded:
        raise SystemExit(f"ERROR: could not fetch waveshare_epd/{name}: {last_error}")
PY
  fi
fi

if "$PYTHON" -c "import qrcode" >/dev/null 2>&1; then
  echo "--> qrcode library already installed in $DEPS_DIR (skipping download)"
else
  echo "==> Installing qrcode==$QRCODE_VERSION from PyPI into $DEPS_DIR"
  PIP_CONFIG_FILE=/dev/null PIP_DISABLE_PIP_VERSION_CHECK=1 "$PYTHON" -m pip install \
    --index-url https://pypi.org/simple --no-cache-dir --no-deps --target "$DEPS_DIR" \
    "qrcode==${QRCODE_VERSION}"
fi

# Optional upload-tool decoders (HEIC/HEIF + RAW/DNG) in the project-local .deps/.
FORMAT_MODULES=(
  "pillow_heif:pillow-heif==${PILLOW_HEIF_VERSION}"
  "rawpy:rawpy==${RAWPY_VERSION}"
)
for entry in "${FORMAT_MODULES[@]}"; do
  module="${entry%%:*}"
  spec="${entry#*:}"
  if "$PYTHON" -c "import ${module}" >/dev/null 2>&1; then
    echo "--> ${module} already installed in $DEPS_DIR (skipping download)"
  elif PIP_CONFIG_FILE=/dev/null PIP_DISABLE_PIP_VERSION_CHECK=1 "$PYTHON" -m pip install \
      --index-url https://pypi.org/simple --only-binary=:all: \
      --no-cache-dir --no-deps --target "$DEPS_DIR" "${spec}" >/dev/null 2>&1; then
    echo "--> ${module} installed in $DEPS_DIR"
  else
    echo "--> Optional ${module} decoder unavailable for this platform/Python; skipping"
  fi
done

echo "==> Verifying selected driver and installed package versions"
"$PYTHON" - "$SELECTED_DRIVER" "$SELECTED_WIDTH" "$SELECTED_HEIGHT" <<'PY'
import importlib
import importlib.metadata as metadata
import sys

try:
    import pillow_heif  # noqa: F401
except ImportError:
    pillow_heif = None
import qrcode
try:
    import rawpy  # noqa: F401
except ImportError:
    rawpy = None

driver, width, height = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
module = importlib.import_module(f"waveshare_epd.{driver}")
if not hasattr(module, "EPD"):
    raise SystemExit(
        f"ERROR: waveshare_epd.{driver} has no EPD class; check [display] driver in config.ini"
    )
module_width = getattr(module, "EPD_WIDTH", width)
module_height = getattr(module, "EPD_HEIGHT", height)
if (int(module_width), int(module_height)) != (width, height):
    raise SystemExit(
        f"ERROR: config.ini says {width}x{height} but waveshare_epd.{driver} is "
        f"{module_width}x{module_height}; fix [display] width/height in config.ini"
    )
qr = qrcode.QRCode(border=2)
qr.add_data("ok")
qr.make(fit=True)
if not qr.get_matrix():
    raise SystemExit("ERROR: qrcode library failed to generate a QR matrix")
versions = []
for name in (
    "pillow",
    "numpy",
    "spidev",
    "gpiozero",
    "qrcode",
    "pillow-heif",
    "rawpy",
):
    try:
        versions.append(f"{name} {metadata.version(name)}")
    except metadata.PackageNotFoundError:
        versions.append(name)
print(f"--> waveshare_epd.{driver} ready: {module_width}x{module_height}")
print("--> " + ", ".join(versions))
PY

echo "==> Initializing photo library (empty photos folder + SQLite settings)"
"$PYTHON" -m ukukhumbula.init_library --config "$ROOT/config.ini"

echo "==> Dependencies installed cleanly."
