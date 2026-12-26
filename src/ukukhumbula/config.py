"""Application configuration loaded from config.ini."""

from __future__ import annotations

import configparser
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_CONFIG_FILE = "config.ini"
CONFIG_ENV_VAR = "UKK_CONFIG"
DISPLAY_SECTION = "display"
DEFAULT_BANNER_SECONDS = 5.0
_DRIVER_NAME_RE = re.compile(r"^[A-Za-z0-9_]+$")


class ConfigError(ValueError):
    """Raised when the configuration file is missing or invalid."""


@dataclass(frozen=True)
class DisplayConfig:
    """The Waveshare e-Paper panel selected in config.ini."""

    driver: str = "epd5in65f"
    width: int = 600
    height: int = 448
    banner_seconds: float = DEFAULT_BANNER_SECONDS

    @property
    def module(self) -> str:
        """Python module path of the Waveshare driver (e.g. waveshare_epd.epd5in65f)."""
        return f"waveshare_epd.{self.driver}"


@dataclass(frozen=True)
class Config:
    """Top-level application configuration."""

    display: DisplayConfig = field(default_factory=DisplayConfig)


def config_path(path: str | Path | None = None, env: Mapping[str, str] | None = None) -> Path:
    """Resolve the config file: explicit path > UKK_CONFIG env var > ./config.ini."""
    if path is not None:
        return Path(path)
    env = os.environ if env is None else env
    configured = env.get(CONFIG_ENV_VAR)
    return Path(configured) if configured else Path(DEFAULT_CONFIG_FILE)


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
    try:
        banner_seconds = section.getfloat("banner_seconds", fallback=DEFAULT_BANNER_SECONDS)
    except (configparser.Error, ValueError) as exc:
        raise ConfigError(
            f"[{DISPLAY_SECTION}] banner_seconds must be a number in {file_path}"
        ) from exc
    if banner_seconds is None or banner_seconds <= 0:
        raise ConfigError(
            f"[{DISPLAY_SECTION}] banner_seconds must be > 0, got {banner_seconds} in {file_path}"
        )
    if width <= 0 or height <= 0:
        raise ConfigError(
            f"[{DISPLAY_SECTION}] width and height must be > 0, got {width}x{height} in {file_path}"
        )
    return Config(
        display=DisplayConfig(
            driver=driver,
            width=width,
            height=height,
            banner_seconds=float(banner_seconds),
        )
    )
