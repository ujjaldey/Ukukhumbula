#!/usr/bin/env bash
# Memorias3 (Ukukhumbula) Raspberry Pi installer.
# Extract the release zip and run:  bash install.sh
# Installs all dependencies (apt + Waveshare driver + decoders + wheel),
# initializes the photo library, installs the systemd service (>memorias3<),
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
WAVESHARE_EPD_SRC="git+https://github.com/waveshare/e-Paper.git@${WAVESHARE_EPD_REF}#subdirectory=RaspberryPi_JetsonNano/python"
QRCODE_VERSION="${QRCODE_VERSION:-8.2}"
PILLOW_HEIF_VERSION="${PILLOW_HEIF_VERSION:-1.1.1}"
RAWPY_VERSION="${RAWPY_VERSION:-0.25.1}"

run_as_user() {
  if [[ "$(id -u)" -eq 0 && "$RUN_USER" != "root" ]]; then
    sudo -H -u "$RUN_USER" "$@"
  else
    "$@"
  fi
}

WHEEL="$(find "$SCRIPT_DIR/wheel" -maxdepth 1 -name 'ukukhumbula-*.whl' -print -quit 2>/dev/null || true)"
if [[ -z "$WHEEL" || ! -f "$WHEEL" ]]; then
  echo "ERROR: wheel not found under $SCRIPT_DIR/wheel" >&2
  exit 1
fi
WHEEL_VERSION="$(basename "$WHEEL" | sed -E 's/^ukukhumbula-([^-]+)-.*/\1/')"
if [[ -z "$WHEEL_VERSION" ]]; then
  echo "ERROR: could not determine wheel version from $WHEEL" >&2
  exit 1
fi

echo "==> Memorias3 installer (version $WHEEL_VERSION)"
echo "    Install directory: $INSTALL_DIR"
echo "    Service user:      $RUN_USER"
echo
# Ensure the Pi hostname resolves via /etc/hosts (avoids sudo's
# "unable to resolve host ...: Name or service not known" warning).
HOST_NAME="$(hostname 2>/dev/null || true)"
if [[ -n "$HOST_NAME" ]] && ! getent hosts "$HOST_NAME" >/dev/null 2>&1; then
  echo "==> Mapping hostname '$HOST_NAME' to 127.0.1.1 in /etc/hosts"
  echo "    (sudo may print one hostname warning for this step)"
  sudo sh -c 'sed -i "/^127\.0\.1\.1[[:space:]]/d" /etc/hosts; printf "127.0.1.1\t%s\n" "$1" >> /etc/hosts' _ "$HOST_NAME"
fi
if command -v systemctl >/dev/null 2>&1 && systemctl is-active "$SERVICE_NAME" >/dev/null 2>&1; then
  echo "==> Stopping running $SERVICE_NAME before installation (releases GPIO/SPI)"
  sudo systemctl stop "$SERVICE_NAME"
fi

config_value() {
  local section="$1" key="$2" file="$3"
  sed -n "/^\[${section}\]/,/^\[/s/^${key}[[:space:]]*=[[:space:]]*//p" "$file" | head -n1 | tr -d '[:space:]'
}
if [[ -f "$INSTALL_DIR/config.ini" ]]; then
  DRIVER="$(config_value display driver "$INSTALL_DIR/config.ini")"
  WIDTH="$(config_value display width "$INSTALL_DIR/config.ini")"
  HEIGHT="$(config_value display height "$INSTALL_DIR/config.ini")"
  if [[ -z "$DRIVER" || -z "$WIDTH" || -z "$HEIGHT" ]]; then
    echo "ERROR: existing $INSTALL_DIR/config.ini is missing [display] driver/width/height" >&2
    exit 2
  fi
  echo "==> Existing config.ini found; retaining it unchanged"
  echo "--> Display from config.ini: $DRIVER (${WIDTH}x${HEIGHT})"
else
  echo "Select your Waveshare e-Paper display type:"
  echo "  1) 7.3inch e-Paper (E)               epd7in3e     800x480  [default]"
  echo "  2) 5.65inch e-Paper Module (F)       epd5in65f    600x448"
  echo "  3) 7.5inch e-Paper (V2)              epd7in5_V2   800x480"
  echo "  4) 7.5inch e-Paper (B) V2            epd7in5b_V2  800x480"
  echo "  5) 2.13inch e-Paper (V3)             epd2in13_V3  122x250"
  echo "  6) Custom Waveshare driver"
  read -rp "Display type [1]: " DISPLAY_CHOICE || DISPLAY_CHOICE=""
  DISPLAY_CHOICE="${DISPLAY_CHOICE:-1}"
  case "$DISPLAY_CHOICE" in
    1) DRIVER="epd7in3e"; WIDTH=800; HEIGHT=480 ;;
    2) DRIVER="epd5in65f"; WIDTH=600; HEIGHT=448 ;;
    3) DRIVER="epd7in5_V2"; WIDTH=800; HEIGHT=480 ;;
    4) DRIVER="epd7in5b_V2"; WIDTH=800; HEIGHT=480 ;;
    5) DRIVER="epd2in13_V3"; WIDTH=122; HEIGHT=250 ;;
    6)
      read -rp "Waveshare driver module name (e.g. epd7in3e): " DRIVER
      read -rp "Panel width in pixels: " WIDTH
      read -rp "Panel height in pixels: " HEIGHT
      ;;
    *) echo "ERROR: invalid display selection: $DISPLAY_CHOICE" >&2; exit 2 ;;
  esac
fi
if [[ ! "$DRIVER" =~ ^[A-Za-z0-9_]+$ || ! "$WIDTH" =~ ^[0-9]+$ || ! "$HEIGHT" =~ ^[0-9]+$ ]]; then
  echo "ERROR: invalid display driver/size" >&2
  exit 2
fi
echo "--> Selected display: $DRIVER (${WIDTH}x${HEIGHT})"

echo "==> Installing system packages (sudo may ask for your password)"
sudo apt-get update -qq
sudo apt-get install -y -qq \
  python3-venv python3-pip python3-pil python3-numpy python3-spidev python3-gpiozero git ca-certificates

if [[ ! -e /dev/spidev0.0 ]]; then
  echo "ERROR: /dev/spidev0.0 not found - SPI is not enabled." >&2
  echo "       Enable it via 'sudo raspi-config' (Interface Options -> SPI -> Yes), reboot, then re-run this installer." >&2
  exit 1
fi
if [[ " $(id -nG "$RUN_USER") " != *" spi "* || " $(id -nG "$RUN_USER") " != *" gpio "* ]]; then
  echo "WARNING: user $RUN_USER is not in both spi and gpio groups." >&2
  echo "         Run: sudo usermod -aG spi,gpio $RUN_USER   then reboot/reconnect." >&2
fi

echo "==> Creating install directory and virtualenv"
sudo mkdir -p "$INSTALL_DIR"
sudo chown -R "$RUN_USER:$RUN_USER" "$INSTALL_DIR"
if [[ ! -x "$INSTALL_DIR/.venv/bin/python" ]]; then
  run_as_user python3 -m venv --system-site-packages "$INSTALL_DIR/.venv"
fi
VENV_PY="$INSTALL_DIR/.venv/bin/python"
DEPS_DIR="$INSTALL_DIR/.deps"
WHEELS_DIR="$INSTALL_DIR/wheels"
run_as_user mkdir -p "$DEPS_DIR" "$WHEELS_DIR"

echo "==> Installing Memorias3 wheel $WHEEL_VERSION"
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

install_dep_if_missing() {
  local module="$1"
  shift
  if run_as_user env PYTHONPATH="$DEPS_DIR" "$VENV_PY" -c \
      "import importlib; importlib.import_module('${module}')" >/dev/null 2>&1; then
    echo "--> ${module} already installed in $DEPS_DIR (skipping download)"
  else
    echo "==> Installing $* into $DEPS_DIR"
    run_as_user env PIP_DISABLE_PIP_VERSION_CHECK=1 GIT_TERMINAL_PROMPT=0 "$VENV_PY" -m pip install \
      --no-cache-dir --no-deps --target "$DEPS_DIR" "$@"
  fi
}

echo "==> Checking/installing Waveshare e-Paper driver and dependencies in $DEPS_DIR"
echo "    (first install downloads the pinned Waveshare repository; may take several minutes)"
install_dep_if_missing "waveshare_epd.${DRIVER}" "$WAVESHARE_EPD_SRC"
install_dep_if_missing qrcode "qrcode==${QRCODE_VERSION}"
install_dep_if_missing pillow_heif "pillow-heif==${PILLOW_HEIF_VERSION}"
install_dep_if_missing rawpy "rawpy==${RAWPY_VERSION}"

echo "==> Configuration"
if [[ -f "$INSTALL_DIR/config.ini" ]]; then
  echo "    Keeping existing $INSTALL_DIR/config.ini unchanged"
else
  cp "$SCRIPT_DIR/config.ini" "$INSTALL_DIR/config.ini"
  sed -i -e "s/^driver = .*/driver = ${DRIVER}/" \
         -e "s/^width = .*/width = ${WIDTH}/" \
         -e "s/^height = .*/height = ${HEIGHT}/" \
         "$INSTALL_DIR/config.ini"
  echo "    Created $INSTALL_DIR/config.ini"
fi

echo "==> Verifying selected display driver"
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
print(f"--> waveshare_epd.{driver} ready ({module_width}x{module_height})")
PY
)

echo "==> Initializing photo library and database"
(
  cd "$INSTALL_DIR"
  run_as_user env PYTHONPATH="$DEPS_DIR" UKK_LOG_DIR="$INSTALL_DIR/logs" "$VENV_PY" \
    -m ukukhumbula.init_library --config "$INSTALL_DIR/config.ini"
)

echo "==> Installing service command and systemd service"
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
echo "==> Configuring service-management permissions for $RUN_USER"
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

echo
# Remove the extracted installer folder (once everything is installed) and add
# a convenient ~/memorias3 symlink to the installed application directory.
EXTRACT_DIR="$SCRIPT_DIR"
LINK_PATH="$RUN_HOME/memorias3"
CURRENT_DIR="$(pwd -P 2>/dev/null || pwd)"
EXTRACT_DIR_REAL="$(cd "$EXTRACT_DIR" 2>/dev/null && pwd -P || printf '%s' "$EXTRACT_DIR")"
if [[ "$EXTRACT_DIR" != "/" && "$EXTRACT_DIR" != "$RUN_HOME" && "$EXTRACT_DIR" != "$INSTALL_DIR" \
      && -f "$EXTRACT_DIR/install.sh" && -d "$EXTRACT_DIR/wheel" ]]; then
  if [[ "$CURRENT_DIR" == "$EXTRACT_DIR_REAL" || "$CURRENT_DIR" == "$EXTRACT_DIR_REAL/"* ]]; then
    # Never delete the directory the user's shell is currently in (would break
    # later commands with getcwd errors).
    echo "--> Extracted installer folder is your current directory; keeping it: $EXTRACT_DIR"
    echo "    Run 'cd -' and then: rm -rf -- $EXTRACT_DIR memorias3-$WHEEL_VERSION-rpi.zip"
  else
    rm -rf -- "$EXTRACT_DIR"
    echo "--> Removed extracted installer folder: $EXTRACT_DIR"
  fi
fi
if [[ ! -e "$LINK_PATH" || -L "$LINK_PATH" ]]; then
  run_as_user ln -sfn "$INSTALL_DIR" "$LINK_PATH"
  echo "--> Linked $LINK_PATH -> $INSTALL_DIR"
else
  echo "WARNING: $LINK_PATH already exists and is not a symlink; not replaced." >&2
fi

echo
echo "==> Memorias3 installed successfully."
echo "    Manage service: memorias3 start | stop | restart | status | logs"
echo "    Web UI:         http://$(hostname).local/ (port 80 default; see config.ini)"
echo "    Version:        $INSTALL_DIR/version.txt ($WHEEL_VERSION)"
echo "    Photos folder:  $LINK_PATH/photos"
echo "    Config file:    $LINK_PATH/config.ini"
echo "    User guide:     $LINK_PATH/README.md"
echo "    Wheel file:     $LINK_PATH/wheels/$(basename "$WHEEL")"
echo "    Cleanup:        cd - && rm -rf /tmp/memorias3-installer memorias3-$WHEEL_VERSION-rpi.zip"
echo "    Data/logs are preserved on reinstall. Uninstall: memorias3 uninstall [--purge]"
