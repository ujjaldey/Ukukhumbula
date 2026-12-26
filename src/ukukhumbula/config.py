"""Application configuration loaded from config.ini."""

from __future__ import annotations

import configparser
import os
import platform
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_CONFIG_FILE = "config.ini"
CONFIG_ENV_VAR = "UKK_CONFIG"
DISPLAY_SECTION = "display"
SLIDESHOW_SECTION = "slideshow"
WEB_SECTION = "web"
HEARTBEAT_SECTION = "heartbeat"
DEFAULT_PHOTOS_DIR = "photos"
DEFAULT_DB_PATH = "data/ukukhumbula.db"
DEFAULT_WEB_HOST = "0.0.0.0"
DEFAULT_WEB_PORT = 8080
DEFAULT_WEB_HOSTNAME = ""
DEFAULT_HEARTBEAT_ENABLED = True
DEFAULT_HEARTBEAT_PIN = 22
# GPIO BCM pins used by the Waveshare e-Paper HAT/driver (SPI + control + power).
DISPLAY_RESERVED_GPIO_PINS: frozenset[int] = frozenset({8, 10, 11, 17, 18, 24, 25})
_WEB_HOSTNAME_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?$")
COLOR_MODES = ("auto", "mono", "bwr", "color", "gray4")
_DRIVER_NAME_RE = re.compile(r"^[A-Za-z0-9_]+$")


class ConfigError(ValueError):
    """Raised when the configuration file is missing or invalid."""


@dataclass(frozen=True)
class DisplayConfig:
    """The Waveshare e-Paper panel selected in config.ini."""

    driver: str = "epd5in65f"
    width: int = 600
    height: int = 448
    color_mode: str = "auto"

    @property
    def module(self) -> str:
        """Python module path of the Waveshare driver (e.g. waveshare_epd.epd5in65f)."""
        return f"waveshare_epd.{self.driver}"


@dataclass(frozen=True)
class SlideshowConfig:
    """Photo folder and SQLite DB paths for the slideshow."""

    photos_dir: str = DEFAULT_PHOTOS_DIR
    db_path: str = DEFAULT_DB_PATH


@dataclass(frozen=True)
class WebConfig:
    """Web UI server bind address/port and public hostname (ini-level, not DB)."""

    host: str = DEFAULT_WEB_HOST
    port: int = DEFAULT_WEB_PORT
    hostname: str = DEFAULT_WEB_HOSTNAME

    def public_hostname(self) -> str:
        """Hostname used in browser/QR URLs (configured or `<system-hostname>.local`)."""
        if self.hostname:
            return self.hostname
        node = platform.node().strip() or "localhost"
        if "." in node:
            return node
        return f"{node}.local"

    def base_url(self, port: int | None = None) -> str:
        """Public web UI URL (also encoded in the banner QR code)."""
        actual_port = self.port if port is None else port
        suffix = "" if actual_port == 80 else f":{actual_port}"
        return f"http://{self.public_hostname()}{suffix}/"


@dataclass(frozen=True)
class HeartbeatConfig:
    """Heartbeat status LED configuration (GPIO BCM pin; ini-level, not DB)."""

    enabled: bool = DEFAULT_HEARTBEAT_ENABLED
    pin: int = DEFAULT_HEARTBEAT_PIN


@dataclass(frozen=True)
class Config:
    """Top-level application configuration."""

    display: DisplayConfig = field(default_factory=DisplayConfig)
    slideshow: SlideshowConfig = field(default_factory=SlideshowConfig)
    web: WebConfig = field(default_factory=WebConfig)
    heartbeat: HeartbeatConfig = field(default_factory=HeartbeatConfig)


def config_path(path: str | Path | None = None, env: Mapping[str, str] | None = None) -> Path:
    """Resolve the config file: explicit path > UKK_CONFIG env var > ./config.ini."""
    if path is not None:
        return Path(path)
    env = os.environ if env is None else env
    configured = env.get(CONFIG_ENV_VAR)
    return Path(configured) if configured else Path(DEFAULT_CONFIG_FILE)


def _required_text(
    section: configparser.SectionProxy, key: str, default: str, file_path: Path
) -> str:
    value = section.get(key, default).strip()
    if not value:
        raise ConfigError(f"[{SLIDESHOW_SECTION}] {key} must not be empty in {file_path}")
    return value


def load_config(path: str | Path | None = None, env: Mapping[str, str] | None = None) -> Config:
    """Load and validate the application config file."""
    file_path = config_path(path, env)
    parser = configparser.ConfigParser(interpolation=None)
    try:
        with file_path.open(encoding="utf-8") as handle:
            parser.read_file(handle)
    except OSError as exc:
        raise ConfigError(f"cannot read config file {file_path}: {exc.strerror or exc}") from exc
    except configparser.Error as exc:
        raise ConfigError(f"invalid config file {file_path}: {exc}") from exc

    if not parser.has_section(DISPLAY_SECTION):
        raise ConfigError(f"missing [{DISPLAY_SECTION}] section in {file_path}")
    section = parser[DISPLAY_SECTION]

    driver = section.get("driver", "").strip()
    if not _DRIVER_NAME_RE.match(driver):
        raise ConfigError(
            f"[{DISPLAY_SECTION}] driver must be a Waveshare module name like "
            f"'epd5in65f', got {driver!r} in {file_path}"
        )
    try:
        width = section.getint("width")
        height = section.getint("height")
    except (configparser.Error, ValueError) as exc:
        raise ConfigError(
            f"[{DISPLAY_SECTION}] width and height must be integers in {file_path}"
        ) from exc
    if width is None or height is None:
        raise ConfigError(
            f"[{DISPLAY_SECTION}] width and height are required integers in {file_path}"
        )
    if width <= 0 or height <= 0:
        raise ConfigError(
            f"[{DISPLAY_SECTION}] width and height must be > 0, got {width}x{height} in {file_path}"
        )
    color_mode = section.get("color_mode", "auto").strip().lower()
    if color_mode not in COLOR_MODES:
        raise ConfigError(
            f"[{DISPLAY_SECTION}] color_mode must be one of {COLOR_MODES}, got {color_mode!r} "
            f"in {file_path}"
        )
    slideshow = SlideshowConfig()
    if parser.has_section(SLIDESHOW_SECTION):
        slide = parser[SLIDESHOW_SECTION]
        slideshow = SlideshowConfig(
            photos_dir=_required_text(slide, "photos_dir", DEFAULT_PHOTOS_DIR, file_path),
            db_path=_required_text(slide, "db_path", DEFAULT_DB_PATH, file_path),
        )

    web = WebConfig()
    if parser.has_section(WEB_SECTION):
        web_section = parser[WEB_SECTION]
        host = web_section.get("host", DEFAULT_WEB_HOST).strip()
        if not host:
            raise ConfigError(f"[{WEB_SECTION}] host must not be empty in {file_path}")
        try:
            port = web_section.getint("port", fallback=DEFAULT_WEB_PORT)
        except (configparser.Error, ValueError) as exc:
            raise ConfigError(f"[{WEB_SECTION}] port must be an integer in {file_path}") from exc
        if port is None or not 0 <= port <= 65535:
            raise ConfigError(
                f"[{WEB_SECTION}] port must be 0..65535 (0 = ephemeral for tests), "
                f"got {port} in {file_path}"
            )
        hostname = web_section.get("hostname", DEFAULT_WEB_HOSTNAME).strip()
        if hostname and not _WEB_HOSTNAME_RE.match(hostname):
            raise ConfigError(
                f"[{WEB_SECTION}] hostname must be a plain hostname like "
                f"'my-pi.local' (no scheme/port/spaces), got {hostname!r} in {file_path}"
            )
        web = WebConfig(host=host, port=int(port), hostname=hostname)

    heartbeat = HeartbeatConfig()
    if parser.has_section(HEARTBEAT_SECTION):
        hb = parser[HEARTBEAT_SECTION]
        enabled_raw = hb.get("enabled", "true").strip().lower()
        if enabled_raw in ("1", "true", "yes", "on"):
            hb_enabled = True
        elif enabled_raw in ("0", "false", "no", "off"):
            hb_enabled = False
        else:
            raise ConfigError(f"[{HEARTBEAT_SECTION}] enabled must be true/false in {file_path}")
        try:
            hb_pin = hb.getint("pin", fallback=DEFAULT_HEARTBEAT_PIN)
        except (configparser.Error, ValueError) as exc:
            raise ConfigError(
                f"[{HEARTBEAT_SECTION}] pin must be an integer in {file_path}"
            ) from exc
        if hb_pin is None or not 0 <= hb_pin <= 27:
            raise ConfigError(
                f"[{HEARTBEAT_SECTION}] pin must be a BCM GPIO 0..27, got {hb_pin} in {file_path}"
            )
        if hb_pin in DISPLAY_RESERVED_GPIO_PINS:
            reserved = ", ".join(str(pin) for pin in sorted(DISPLAY_RESERVED_GPIO_PINS))
            raise ConfigError(
                f"[{HEARTBEAT_SECTION}] pin {hb_pin} is reserved for the Waveshare "
                f"display ({reserved}); choose a free GPIO pin in {file_path}"
            )
        heartbeat = HeartbeatConfig(enabled=hb_enabled, pin=int(hb_pin))

    return Config(
        display=DisplayConfig(
            driver=driver,
            width=width,
            height=height,
            color_mode=color_mode,
        ),
        slideshow=slideshow,
        web=web,
        heartbeat=heartbeat,
    )
