#!/usr/bin/env bash
# Memorias3 (Ukukhumbula) Raspberry Pi installer.
# Extract the release zip and run:  bash installer.sh
# Installs all dependencies (apt + Waveshare driver + decoders + wheel),
# initializes the photo library, installs the systemd service (memorias3),
# enables auto-start on boot and starts it. Also installs the `memorias3`
# service control command (start/stop/restart/status/logs).
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
INSTALL_DIR="${MEMORIAS3_DIR:-/opt/memorias3}"
RUN_USER="${SUDO_USER:-$(id -un)}"
RUN_HOME="$(getent passwd "$RUN_USER" 2>/dev/null | cut -d: -f6 || true)"
if [[ -z "$RUN_HOME" ]]; then
  RUN_HOME="$(eval echo "~$RUN_USER")"
fi
SERVICE_NAME="memorias3.service"
WAVESHARE_EPD_REF="${WAVESHARE_EPD_REF:-d28b3c4cfc78eef1c6cd6e6e3013654e449d2864}"
QRCODE_VERSION="${QRCODE_VERSION:-8.2}"
PILLOW_HEIF_VERSION="${PILLOW_HEIF_VERSION:-1.1.1}"
RAWPY_VERSION="${RAWPY_VERSION:-0.25.1}"

# ---------------------------------------------------------------------------
# Terminal UI helpers (colors only when attached to a terminal)
# ---------------------------------------------------------------------------
if [[ -t 1 ]] && command -v tput >/dev/null 2>&1; then
  BOLD="$(tput bold 2>/dev/null || true)"
  DIM="$(tput dim 2>/dev/null || true)"
  BLUE="$(tput setaf 4 2>/dev/null || true)"
  CYAN="$(tput setaf 6 2>/dev/null || true)"
  GREEN="$(tput setaf 2 2>/dev/null || true)"
  YELLOW="$(tput setaf 3 2>/dev/null || true)"
  RED="$(tput setaf 1 2>/dev/null || true)"
  RESET="$(tput sgr0 2>/dev/null || true)"
else
  BOLD="" DIM="" BLUE="" CYAN="" GREEN="" YELLOW="" RED="" RESET=""
fi
TOTAL_STEPS=9
CURRENT_STEP=0

show_progress() {
  local label="$1"
  CURRENT_STEP=$((CURRENT_STEP + 1))
  local pct=$((CURRENT_STEP * 100 / TOTAL_STEPS))
  local filled=$((pct / 5))
  local empty=$((20 - filled))
  local bar
  bar="$(printf '%*s' "$filled" '' | tr ' ' '#')$(printf '%*s' "$empty" '' | tr ' ' '-')"
  printf '\n%s[%s] %3d%%%s %s%s%s\n' \
    "${BLUE}${BOLD}" "$bar" "$pct" "${RESET}" "${BOLD}" "$label" "${RESET}"
}

info() { printf '  %s▸%s %s\n' "$CYAN" "$RESET" "$*"; }
ok() { printf '  %s✔%s %s\n' "$GREEN" "$RESET" "$*"; }
warn() { printf '  %s!%s %s\n' "$YELLOW" "$RESET" "$*" >&2; }
fail() { printf '  %s✖%s %s\n' "$RED" "$RESET" "$*" >&2; }

prompt() {
  local label="$1"
  local default="$2"
  local var="$3"
  local answer=""
  read -rp "  ${CYAN}?${RESET} ${label} [${default}]: " answer || answer=""
  printf -v "$var" '%s' "${answer:-$default}"
}

run_as_user() {
  if [[ "$(id -u)" -eq 0 && "$RUN_USER" != "root" ]]; then
    sudo -H -u "$RUN_USER" "$@"
  else
    "$@"
  fi
}

WHEEL="$(find "$SCRIPT_DIR/wheel" -maxdepth 1 -name 'ukukhumbula-*.whl' -print -quit 2>/dev/null || true)"
if [[ -z "$WHEEL" || ! -f "$WHEEL" ]]; then
  # Installed layout: /usr/local/lib/memorias3/scripts/installer.sh -> /opt/memorias3/wheels/
  WHEEL="$(find "$INSTALL_DIR/wheels" -maxdepth 1 -name 'ukukhumbula-*.whl' -print -quit 2>/dev/null || true)"
fi
if [[ -z "$WHEEL" || ! -f "$WHEEL" ]]; then
  fail "wheel not found under $SCRIPT_DIR/wheel or $INSTALL_DIR/wheels"
  exit 1
fi
WHEEL_VERSION="$(basename "$WHEEL" | sed -E 's/^ukukhumbula-([^-]+)-.*/\1/')"
if [[ -z "$WHEEL_VERSION" ]]; then
  fail "could not determine wheel version from $WHEEL"
  exit 1
fi

printf '\n%s%s Memorias3 Installer %s%s%s\n' "$BOLD" "$BLUE" "$RESET" "$DIM" "v${WHEEL_VERSION}"
printf '  %sInstall directory:%s %s\n' "$DIM" "$RESET" "$INSTALL_DIR"
printf '  %sService user:     %s %s\n\n' "$DIM" "$RESET" "$RUN_USER"

# ---------------------------------------------------------------------------
# Step 1: Preflight
# ---------------------------------------------------------------------------
show_progress "Preflight checks"

# Ensure the Pi hostname resolves via /etc/hosts (avoids sudo's
# "unable to resolve host ...: Name or service not known" warning).
HOST_NAME="$(hostname 2>/dev/null || true)"
if [[ -n "$HOST_NAME" ]] && ! getent hosts "$HOST_NAME" >/dev/null 2>&1; then
  info "Mapping hostname '$HOST_NAME' to 127.0.1.1 in /etc/hosts (sudo may warn once)"
  sudo sh -c 'sed -i "/^127\.0\.1\.1[[:space:]]/d" /etc/hosts; printf "127.0.1.1\t%s\n" "$1" >> /etc/hosts' _ "$HOST_NAME"
fi
if command -v systemctl >/dev/null 2>&1 && systemctl is-active "$SERVICE_NAME" >/dev/null 2>&1; then
  info "Stopping running $SERVICE_NAME (releases GPIO/SPI pins)"
  sudo systemctl stop "$SERVICE_NAME"
fi
if [[ ! -e /dev/spidev0.0 ]]; then
  fail "/dev/spidev0.0 not found - SPI is not enabled."
  printf '     Enable it via sudo raspi-config (Interface Options -> SPI -> Yes), reboot, then retry.\n' >&2
  exit 1
fi
if [[ " $(id -nG "$RUN_USER") " != *" spi "* || " $(id -nG "$RUN_USER") " != *" gpio "* ]]; then
  warn "User $RUN_USER is not in both spi and gpio groups."
  warn "Run: sudo usermod -aG spi,gpio $RUN_USER   then reboot/reconnect."
fi
ok "SPI available and preflight checks passed"

config_value() {
  local section="$1" key="$2" file="$3"
  sed -n "/^\[${section}\]/,/^\[/s/^${key}[[:space:]]*=[[:space:]]*//p" "$file" | head -n1 | tr -d '[:space:]'
}

DEFAULT_DRIVER="epd7in3e"
DEFAULT_WIDTH="800"
DEFAULT_HEIGHT="480"
DEFAULT_DISPLAY_CHOICE="1"
DEFAULT_COLOR_MODE="auto"
DEFAULT_WEB_HOST="0.0.0.0"
DEFAULT_WEB_PORT="80"
DEFAULT_WEB_HOSTNAME=""
DEFAULT_HEARTBEAT_ANSWER="Y"
DEFAULT_HEARTBEAT_PIN="22"
DEFAULT_PHOTOS_DIR="photos"
DEFAULT_DB_PATH="data/ukukhumbula.db"
CONFIG_EXISTS=0
CONFIG_FILE="$INSTALL_DIR/config.ini"
if [[ -f "$CONFIG_FILE" ]]; then
  CONFIG_EXISTS=1
  DEFAULT_DRIVER="$(config_value display driver "$CONFIG_FILE")"
  DEFAULT_WIDTH="$(config_value display width "$CONFIG_FILE")"
  DEFAULT_HEIGHT="$(config_value display height "$CONFIG_FILE")"
  if [[ -z "$DEFAULT_DRIVER" || -z "$DEFAULT_WIDTH" || -z "$DEFAULT_HEIGHT" ]]; then
    fail "Existing $CONFIG_FILE is missing [display] driver/width/height"
    exit 2
  fi
  existing_color="$(config_value display color_mode "$CONFIG_FILE")"
  DEFAULT_COLOR_MODE="${existing_color:-auto}"
  existing_web_host="$(config_value web host "$CONFIG_FILE")"
  DEFAULT_WEB_HOST="${existing_web_host:-0.0.0.0}"
  existing_web_port="$(config_value web port "$CONFIG_FILE")"
  DEFAULT_WEB_PORT="${existing_web_port:-80}"
  DEFAULT_WEB_HOSTNAME="$(config_value web hostname "$CONFIG_FILE")"
  existing_hb="$(config_value heartbeat enabled "$CONFIG_FILE")"
  case "${existing_hb,,}" in
    false|0|no|off) DEFAULT_HEARTBEAT_ANSWER="n" ;;
    *) DEFAULT_HEARTBEAT_ANSWER="Y" ;;
  esac
  existing_pin="$(config_value heartbeat pin "$CONFIG_FILE")"
  DEFAULT_HEARTBEAT_PIN="${existing_pin:-22}"
  existing_photos="$(config_value slideshow photos_dir "$CONFIG_FILE")"
  DEFAULT_PHOTOS_DIR="${existing_photos:-photos}"
  existing_db="$(config_value slideshow db_path "$CONFIG_FILE")"
  DEFAULT_DB_PATH="${existing_db:-data/ukukhumbula.db}"
  case "$DEFAULT_DRIVER:$DEFAULT_WIDTH:$DEFAULT_HEIGHT" in
    epd7in3e:800:480) DEFAULT_DISPLAY_CHOICE="1" ;;
    epd5in65f:600:448) DEFAULT_DISPLAY_CHOICE="2" ;;
    epd7in5_V2:800:480) DEFAULT_DISPLAY_CHOICE="3" ;;
    epd7in5b_V2:800:480) DEFAULT_DISPLAY_CHOICE="4" ;;
    epd2in13_V3:122:250) DEFAULT_DISPLAY_CHOICE="5" ;;
    *) DEFAULT_DISPLAY_CHOICE="6" ;;
  esac
  ok "Existing config.ini found; values pre-filled as defaults ($DEFAULT_DRIVER ${DEFAULT_WIDTH}x${DEFAULT_HEIGHT})"
fi

printf '\n%sDevice configuration%s %s(press Enter to accept defaults)%s\n' \
  "$BOLD" "$RESET" "$DIM" "$RESET"
echo "  Select your Waveshare e-Paper display type:"
echo "    1) 7.3inch e-Paper (E)               epd7in3e     800x480  [default]"
echo "    2) 5.65inch e-Paper Module (F)       epd5in65f    600x448"
echo "    3) 7.5inch e-Paper (V2)              epd7in5_V2   800x480"
echo "    4) 7.5inch e-Paper (B) V2            epd7in5b_V2  800x480"
echo "    5) 2.13inch e-Paper (V3)             epd2in13_V3  122x250"
echo "    6) Custom Waveshare driver"
if [[ "$DEFAULT_DISPLAY_CHOICE" == "6" ]]; then
  DISPLAY_DEFAULT_LABEL="6 = custom: $DEFAULT_DRIVER ${DEFAULT_WIDTH}x${DEFAULT_HEIGHT}"
else
  DISPLAY_DEFAULT_LABEL="$DEFAULT_DISPLAY_CHOICE = $DEFAULT_DRIVER ${DEFAULT_WIDTH}x${DEFAULT_HEIGHT}"
fi
read -rp "  ${CYAN}?${RESET} Display type [$DISPLAY_DEFAULT_LABEL]: " DISPLAY_CHOICE || DISPLAY_CHOICE=""
DISPLAY_CHOICE="${DISPLAY_CHOICE:-$DEFAULT_DISPLAY_CHOICE}"
case "$DISPLAY_CHOICE" in
  1) DRIVER="epd7in3e"; WIDTH=800; HEIGHT=480 ;;
  2) DRIVER="epd5in65f"; WIDTH=600; HEIGHT=448 ;;
  3) DRIVER="epd7in5_V2"; WIDTH=800; HEIGHT=480 ;;
  4) DRIVER="epd7in5b_V2"; WIDTH=800; HEIGHT=480 ;;
  5) DRIVER="epd2in13_V3"; WIDTH=122; HEIGHT=250 ;;
  6)
    prompt "Waveshare driver module name" "$DEFAULT_DRIVER" DRIVER
    prompt "Panel width in pixels" "$DEFAULT_WIDTH" WIDTH
    prompt "Panel height in pixels" "$DEFAULT_HEIGHT" HEIGHT
    ;;
  *) fail "Invalid display selection: $DISPLAY_CHOICE"; exit 2 ;;
esac
if [[ ! "$DRIVER" =~ ^[A-Za-z0-9_]+$ || ! "$WIDTH" =~ ^[0-9]+$ || ! "$HEIGHT" =~ ^[0-9]+$ ]]; then
  fail "Invalid display driver/size"
  exit 2
fi

while true; do
  prompt "Display color mode (auto/mono/bwr/color/gray4)" "$DEFAULT_COLOR_MODE" COLOR_MODE
  COLOR_MODE="${COLOR_MODE,,}"
  case "$COLOR_MODE" in
    auto|mono|bwr|color|gray4) break ;;
    *) fail "Color mode must be auto, mono, bwr, color or gray4" ;;
  esac
done

while true; do
  prompt "Web UI bind host" "$DEFAULT_WEB_HOST" WEB_HOST
  [[ -n "$WEB_HOST" ]] && break
  fail "Web UI bind host must not be empty"
done

while true; do
  prompt "Web UI port" "$DEFAULT_WEB_PORT" WEB_PORT
  if [[ "$WEB_PORT" =~ ^(0|[1-9][0-9]*)$ ]] && ((WEB_PORT >= 1 && WEB_PORT <= 65535)); then
    break
  fi
  fail "Port must be an integer between 1 and 65535"
done

while true; do
  if [[ -n "$DEFAULT_WEB_HOSTNAME" ]]; then
    read -rp "  ${CYAN}?${RESET} Web UI hostname [$DEFAULT_WEB_HOSTNAME, 'auto' = blank]: " WEB_HOSTNAME || WEB_HOSTNAME=""
    case "$WEB_HOSTNAME" in
      "") WEB_HOSTNAME="$DEFAULT_WEB_HOSTNAME" ;;
      auto|AUTO) WEB_HOSTNAME="" ;;
    esac
  else
    read -rp "  ${CYAN}?${RESET} Web UI hostname [blank = auto: $(hostname).local]: " WEB_HOSTNAME || WEB_HOSTNAME=""
  fi
  WEB_HOSTNAME="$(printf '%s' "$WEB_HOSTNAME" | tr -d '[:space:]')"
  if [[ -z "$WEB_HOSTNAME" || "$WEB_HOSTNAME" =~ ^[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?$ ]]; then
    break
  fi
  fail "Hostname must be a plain hostname like my-pi.local (no scheme/port)"
done

while true; do
  prompt "Enable heartbeat status LED? (y/n)" "$DEFAULT_HEARTBEAT_ANSWER" HEARTBEAT_ANSWER
  case "${HEARTBEAT_ANSWER,,}" in
    ""|y|yes|1|true|on) HEARTBEAT_ENABLED="true"; break ;;
    n|no|0|false|off) HEARTBEAT_ENABLED="false"; break ;;
    *) fail "Please answer Y or n" ;;
  esac
done
HEARTBEAT_PIN="$DEFAULT_HEARTBEAT_PIN"
if [[ "$HEARTBEAT_ENABLED" == "true" ]]; then
  while true; do
    prompt "Heartbeat LED GPIO pin (BCM)" "$DEFAULT_HEARTBEAT_PIN" HEARTBEAT_PIN
    if [[ "$HEARTBEAT_PIN" =~ ^(0|[1-9][0-9]*)$ ]] \
        && ((HEARTBEAT_PIN >= 0 && HEARTBEAT_PIN <= 27)) \
        && [[ " 8 10 11 17 18 24 25 " != *" $HEARTBEAT_PIN "* ]]; then
      break
    fi
    fail "Pin must be 0-27 and not a display pin (8, 10, 11, 17, 18, 24, 25)"
  done
fi

while true; do
  prompt "Photos folder" "$DEFAULT_PHOTOS_DIR" PHOTOS_DIR
  [[ -n "$PHOTOS_DIR" ]] && break
  fail "Photos folder must not be empty"
done
while true; do
  prompt "Database path" "$DEFAULT_DB_PATH" DB_PATH
  [[ -n "$DB_PATH" ]] && break
  fail "Database path must not be empty"
done
printf '\n'

# ---------------------------------------------------------------------------
# Step 2: System packages
# ---------------------------------------------------------------------------
show_progress "System packages"
APT_PACKAGES=(
  python3-venv python3-pip python3-pil python3-numpy python3-spidev
  python3-gpiozero ca-certificates
)
MISSING_APT=()
for pkg in "${APT_PACKAGES[@]}"; do
  if ! dpkg -s "$pkg" >/dev/null 2>&1; then
    MISSING_APT+=("$pkg")
  fi
done
if ((${#MISSING_APT[@]} > 0)); then
  info "Installing missing packages: ${MISSING_APT[*]} (sudo may ask for your password)"
  sudo apt-get update -qq
  sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq "${MISSING_APT[@]}"
else
  ok "All required system packages are already installed"
fi

# ---------------------------------------------------------------------------
# Step 3: Virtualenv
# ---------------------------------------------------------------------------
show_progress "Python environment"
sudo mkdir -p "$INSTALL_DIR"
sudo chown -R "$RUN_USER:$RUN_USER" "$INSTALL_DIR"
if [[ ! -x "$INSTALL_DIR/.venv/bin/python" ]]; then
  run_as_user python3 -m venv --system-site-packages "$INSTALL_DIR/.venv"
  ok "Created virtualenv at $INSTALL_DIR/.venv"
else
  ok "Reusing virtualenv at $INSTALL_DIR/.venv"
fi
VENV_PY="$INSTALL_DIR/.venv/bin/python"
DEPS_DIR="$INSTALL_DIR/.deps"
WHEELS_DIR="$INSTALL_DIR/wheels"
run_as_user mkdir -p "$DEPS_DIR" "$WHEELS_DIR"

# ---------------------------------------------------------------------------
# Step 4: Application files
# ---------------------------------------------------------------------------
show_progress "Application files"
info "Installing Memorias3 wheel $WHEEL_VERSION"
run_as_user env PIP_DISABLE_PIP_VERSION_CHECK=1 "$VENV_PY" -m pip install \
  --no-cache-dir --no-deps --force-reinstall "$WHEEL"
run_as_user cp -f "$WHEEL" "$WHEELS_DIR/$(basename "$WHEEL")"
printf '%s\n' "$WHEEL_VERSION" | run_as_user tee "$INSTALL_DIR/version.txt" >/dev/null
if [[ -f "$SCRIPT_DIR/README.md" ]]; then
  run_as_user cp -f "$SCRIPT_DIR/README.md" "$INSTALL_DIR/README.md"
elif [[ -f "$SCRIPT_DIR/USER_GUIDE.md" ]]; then
  run_as_user cp -f "$SCRIPT_DIR/USER_GUIDE.md" "$INSTALL_DIR/README.md"
fi
if [[ -f "$SCRIPT_DIR/LICENSE" ]]; then
  run_as_user cp -f "$SCRIPT_DIR/LICENSE" "$INSTALL_DIR/LICENSE"
fi
# Install helper scripts outside /opt under /usr/local, with commands on PATH.
SCRIPTS_DIR="/usr/local/lib/memorias3/scripts"
sudo rm -rf "$INSTALL_DIR/scripts"  # remove legacy copies from older installs
sudo mkdir -p "$SCRIPTS_DIR"
INSTALLER_SRC="$SCRIPT_DIR/installer.sh"
if [[ ! -f "$INSTALLER_SRC" ]]; then
  INSTALLER_SRC="$SCRIPT_DIR/scripts/installer.sh"
fi
UPLOADER_SRC="$SCRIPT_DIR/scripts/uploader.sh"
if [[ ! -f "$UPLOADER_SRC" ]]; then
  UPLOADER_SRC="$SCRIPT_DIR/uploader.sh"
fi
UNINSTALLER_SRC="$SCRIPT_DIR/scripts/uninstaller.sh"
if [[ ! -f "$UNINSTALLER_SRC" ]]; then
  UNINSTALLER_SRC="$SCRIPT_DIR/uninstaller.sh"
fi
sudo install -m 0755 "$INSTALLER_SRC" "$SCRIPTS_DIR/installer.sh"
sudo install -m 0755 "$SCRIPT_DIR/memorias3" "$SCRIPTS_DIR/memorias3"
sudo install -m 0644 "$SCRIPT_DIR/config.ini" "$SCRIPTS_DIR/config.ini"
if [[ -f "$SCRIPT_DIR/README.md" ]]; then
  sudo install -m 0644 "$SCRIPT_DIR/README.md" "$SCRIPTS_DIR/README.md"
fi
if [[ -f "$SCRIPT_DIR/LICENSE" ]]; then
  sudo install -m 0644 "$SCRIPT_DIR/LICENSE" "$SCRIPTS_DIR/LICENSE"
fi
if [[ -f "$UPLOADER_SRC" ]]; then
  sudo install -m 0755 "$UPLOADER_SRC" "$SCRIPTS_DIR/uploader.sh"
fi
if [[ -f "$UNINSTALLER_SRC" ]]; then
  sudo install -m 0755 "$UNINSTALLER_SRC" "$SCRIPTS_DIR/uninstaller.sh"
fi
sudo ln -sfn "$SCRIPTS_DIR/uploader.sh" /usr/local/bin/memorias3-uploader
sudo ln -sfn "$SCRIPTS_DIR/installer.sh" /usr/local/bin/memorias3-installer
sudo ln -sfn "$SCRIPTS_DIR/uninstaller.sh" /usr/local/bin/memorias3-uninstaller
ok "Scripts installed ($SCRIPTS_DIR; commands: memorias3-installer | memorias3-uploader | memorias3-uninstaller)"

# ---------------------------------------------------------------------------
# Step 5: Waveshare driver + Python dependencies
# ---------------------------------------------------------------------------
show_progress "Display driver & Python dependencies"

install_waveshare_driver() {
  local driver="$1"
  if run_as_user env PYTHONPATH="$DEPS_DIR" "$VENV_PY" -c \
      "import importlib; importlib.import_module('waveshare_epd.${driver}')" >/dev/null 2>&1; then
    ok "waveshare_epd.${driver} already installed (skipping download)"
    return
  fi
  info "Downloading Waveshare driver waveshare_epd.${driver} (pinned commit)"
  run_as_user "$VENV_PY" - "$DEPS_DIR" "$WAVESHARE_EPD_REF" "$driver" <<'PY'
import pathlib
import sys
import urllib.request

deps_dir, ref, driver = sys.argv[1], sys.argv[2], sys.argv[3]
base = (
    "https://raw.githubusercontent.com/waveshareteam/e-Paper/"
    f"{ref}/RaspberryPi_JetsonNano/python/lib/waveshare_epd"
)
target = pathlib.Path(deps_dir) / "waveshare_epd"
target.mkdir(parents=True, exist_ok=True)
for name in ("__init__.py", "epdconfig.py", f"{driver}.py"):
    with urllib.request.urlopen(f"{base}/{name}", timeout=60) as response:
        target.joinpath(name).write_bytes(response.read())
    print(f"  \u2714 downloaded waveshare_epd/{name}")
PY
}

install_python_deps() {
  local entry module spec
  if run_as_user env PYTHONPATH="$DEPS_DIR" "$VENV_PY" -c \
      "import qrcode" >/dev/null 2>&1; then
    ok "qrcode already installed (skipping download)"
  else
    info "Installing qrcode==${QRCODE_VERSION} from PyPI"
    run_as_user env PIP_CONFIG_FILE=/dev/null PIP_DISABLE_PIP_VERSION_CHECK=1 \
      "$VENV_PY" -m pip install --index-url https://pypi.org/simple \
      --no-cache-dir --no-deps --target "$DEPS_DIR" "qrcode==${QRCODE_VERSION}"
  fi
  # Optional HEIC/RAW decoders: install wheel only when available for this platform.
  for entry in \
      "pillow_heif:pillow-heif==${PILLOW_HEIF_VERSION}" \
      "rawpy:rawpy==${RAWPY_VERSION}"; do
    module="${entry%%:*}"
    spec="${entry#*:}"
    if run_as_user env PYTHONPATH="$DEPS_DIR" "$VENV_PY" -c \
        "import importlib; importlib.import_module('${module}')" >/dev/null 2>&1; then
      ok "${module} already installed (skipping download)"
    elif run_as_user env PIP_CONFIG_FILE=/dev/null PIP_DISABLE_PIP_VERSION_CHECK=1 \
        "$VENV_PY" -m pip install --index-url https://pypi.org/simple --only-binary=:all: \
        --no-cache-dir --no-deps --target "$DEPS_DIR" "$spec" >/dev/null 2>&1; then
      ok "${module} installed"
    else
      warn "Optional ${module} decoder is not available for this platform/Python; skipping"
    fi
  done
}

install_waveshare_driver "$DRIVER"
install_python_deps

# ---------------------------------------------------------------------------
# Step 6: Configuration
# ---------------------------------------------------------------------------
show_progress "Configuration"
if [[ "$CONFIG_EXISTS" -eq 0 ]]; then
  run_as_user cp "$SCRIPT_DIR/config.ini" "$INSTALL_DIR/config.ini"
fi
run_as_user "$VENV_PY" - "$INSTALL_DIR/config.ini" \
  "$DRIVER" "$WIDTH" "$HEIGHT" "$COLOR_MODE" \
  "$WEB_HOST" "$WEB_PORT" "$WEB_HOSTNAME" \
  "$HEARTBEAT_ENABLED" "$HEARTBEAT_PIN" \
  "$PHOTOS_DIR" "$DB_PATH" <<'PY'
import re
import sys
from pathlib import Path

path = Path(sys.argv[1])
updates = {
    ("display", "driver"): sys.argv[2],
    ("display", "width"): sys.argv[3],
    ("display", "height"): sys.argv[4],
    ("display", "color_mode"): sys.argv[5],
    ("web", "host"): sys.argv[6],
    ("web", "port"): sys.argv[7],
    ("web", "hostname"): sys.argv[8],
    ("heartbeat", "enabled"): sys.argv[9],
    ("heartbeat", "pin"): sys.argv[10],
    ("slideshow", "photos_dir"): sys.argv[11],
    ("slideshow", "db_path"): sys.argv[12],
}
lines = path.read_text(encoding="utf-8").splitlines()
section = None
for index, line in enumerate(lines):
    match = re.match(r"\s*\[([^\]]+)\]\s*$", line)
    if match:
        section = match.group(1).strip()
        continue
    if section and not line.lstrip().startswith(("#", ";")) and "=" in line:
        key = line.split("=", 1)[0].strip()
        value = updates.get((section, key))
        if value is not None:
            lines[index] = f"{key} = {value}"
path.write_text("\n".join(lines) + "\n", encoding="utf-8")
PY
if [[ "$CONFIG_EXISTS" -eq 0 ]]; then
  ok "Created $INSTALL_DIR/config.ini"
else
  echo "==> Existing config.ini found; retaining your values unless changed"
  ok "Updated existing $INSTALL_DIR/config.ini from your choices"
fi

# ---------------------------------------------------------------------------
# Step 7: Display driver verification
# ---------------------------------------------------------------------------
show_progress "Display verification"
(
  cd "$INSTALL_DIR"
  run_as_user env PYTHONPATH="$DEPS_DIR" "$VENV_PY" - "$DRIVER" "$WIDTH" "$HEIGHT" <<'PY'
import importlib
import sys

driver, width, height = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
module = importlib.import_module(f"waveshare_epd.{driver}")
if not hasattr(module, "EPD"):
    raise SystemExit(f"ERROR: waveshare_epd.{driver} has no EPD class")
module_width = int(getattr(module, "EPD_WIDTH", width))
module_height = int(getattr(module, "EPD_HEIGHT", height))
if (module_width, module_height) != (width, height):
    raise SystemExit(
        f"ERROR: selected panel {width}x{height} does not match waveshare_epd.{driver} "
        f"({module_width}x{module_height})"
    )
print(f"  \u2714 waveshare_epd.{driver} ready ({module_width}x{module_height})")
PY
)

# ---------------------------------------------------------------------------
# Step 8: Photo library
# ---------------------------------------------------------------------------
show_progress "Photo library"
(
  cd "$INSTALL_DIR"
  run_as_user env PYTHONPATH="$DEPS_DIR" UKK_LOG_DIR="$INSTALL_DIR/logs" "$VENV_PY" \
    -m ukukhumbula.init_library --config "$INSTALL_DIR/config.ini"
)
ok "Photo library and database ready"

# ---------------------------------------------------------------------------
# Step 9: Service installation
# ---------------------------------------------------------------------------
show_progress "Service installation"
sudo install -m 0755 "$SCRIPT_DIR/memorias3" /usr/local/bin/memorias3
# Remove legacy drop-in that restricted capabilities (blocked sudo/restart).
sudo rm -f "/etc/systemd/system/$SERVICE_NAME.d/port80.conf"
sudo tee "/etc/systemd/system/$SERVICE_NAME" >/dev/null <<UNIT
[Unit]
Description=Memorias3 (Ukukhumbula) e-Paper photo frame
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=$RUN_USER
WorkingDirectory=$INSTALL_DIR
Environment=PYTHONPATH=$DEPS_DIR
Environment=UKK_CONFIG=$INSTALL_DIR/config.ini
ExecStart=$VENV_PY -m ukukhumbula --config $INSTALL_DIR/config.ini
Restart=on-failure
RestartSec=10
# Allow binding ports below 1024 (e.g. port = 80 in config.ini) as the service user.
AmbientCapabilities=CAP_NET_BIND_SERVICE

[Install]
WantedBy=multi-user.target
UNIT

SYSTEMCTL_BIN="$(command -v systemctl 2>/dev/null || true)"
if [[ -z "$SYSTEMCTL_BIN" ]]; then
  SYSTEMCTL_BIN="/usr/bin/systemctl"
fi
sudo tee /etc/sudoers.d/memorias3 >/dev/null <<SUDOERS
# Allow $RUN_USER to manage the Memorias3 service via the memorias3 command/web UI.
$RUN_USER ALL=(root) NOPASSWD: $SYSTEMCTL_BIN start memorias3.service, $SYSTEMCTL_BIN stop memorias3.service, $SYSTEMCTL_BIN restart memorias3.service, $SYSTEMCTL_BIN enable memorias3.service, $SYSTEMCTL_BIN disable memorias3.service
SUDOERS
sudo chmod 0440 /etc/sudoers.d/memorias3
if command -v visudo >/dev/null 2>&1; then
  sudo visudo -cf /etc/sudoers.d/memorias3 >/dev/null
fi
sudo systemctl daemon-reload
sudo systemctl enable "$SERVICE_NAME"
sudo systemctl restart "$SERVICE_NAME"
ok "Service installed, enabled and started"

# ---------------------------------------------------------------------------
# Post-install cleanup / link
# ---------------------------------------------------------------------------
EXTRACT_DIR="$SCRIPT_DIR"
LINK_PATH="$RUN_HOME/memorias3"
CURRENT_DIR="$(pwd -P 2>/dev/null || pwd)"
EXTRACT_DIR_REAL="$(cd "$EXTRACT_DIR" 2>/dev/null && pwd -P || printf '%s' "$EXTRACT_DIR")"
if [[ "$EXTRACT_DIR" != "/" && "$EXTRACT_DIR" != "$RUN_HOME" && "$EXTRACT_DIR" != "$INSTALL_DIR" \
      && -f "$EXTRACT_DIR/installer.sh" && -d "$EXTRACT_DIR/wheel" ]]; then
  if [[ "$CURRENT_DIR" == "$EXTRACT_DIR_REAL" || "$CURRENT_DIR" == "$EXTRACT_DIR_REAL/"* ]]; then
    info "Extracted installer folder is your current directory; keeping it: $EXTRACT_DIR"
    info "Run 'cd -' and then: rm -rf -- $EXTRACT_DIR memorias3-$WHEEL_VERSION-rpi.zip"
  else
    rm -rf -- "$EXTRACT_DIR"
    info "Removed extracted installer folder: $EXTRACT_DIR"
  fi
fi
if [[ ! -e "$LINK_PATH" || -L "$LINK_PATH" ]]; then
  run_as_user ln -sfn "$INSTALL_DIR" "$LINK_PATH"
  info "Linked $LINK_PATH -> $INSTALL_DIR"
else
  warn "$LINK_PATH already exists and is not a symlink; not replaced."
fi

# Final URL from the saved config
WEB_PORT_FINAL="$(config_value web port "$INSTALL_DIR/config.ini")"
WEB_HOSTNAME_FINAL="$(config_value web hostname "$INSTALL_DIR/config.ini")"
if [[ -n "$WEB_HOSTNAME_FINAL" ]]; then
  UI_HOST="$WEB_HOSTNAME_FINAL"
else
  UI_HOST="$(hostname).local"
fi
if [[ "$WEB_PORT_FINAL" == "80" ]]; then
  WEB_UI_URL="http://$UI_HOST/"
else
  WEB_UI_URL="http://$UI_HOST:$WEB_PORT_FINAL/"
fi

printf '\n%s%s✔ Memorias3 installation complete%s\n\n' "$BOLD" "$GREEN" "$RESET"
printf '  %sManage service:%s memorias3 start | stop | restart | status | logs\n' "$BOLD" "$RESET"
printf '  %sWeb UI:%s         %s\n' "$BOLD" "$RESET" "$WEB_UI_URL"
printf '  %sVersion:%s        %s\n' "$BOLD" "$RESET" "$WHEEL_VERSION"
printf '  %sConfig file:%s    %s\n' "$BOLD" "$RESET" "$INSTALL_DIR/config.ini"
printf '  %sPhotos folder:%s  %s\n' "$BOLD" "$RESET" "$LINK_PATH/photos"
printf '  %sUser guide:%s     %s\n' "$BOLD" "$RESET" "$LINK_PATH/README.md"
printf '  %sCleanup:%s        cd - && rm -rf /tmp/memorias3-installer memorias3-%s-rpi.zip\n' \
  "$BOLD" "$RESET" "$WHEEL_VERSION"
