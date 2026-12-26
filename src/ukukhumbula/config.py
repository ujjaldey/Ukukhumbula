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
SLIDESHOW_SECTION = "slideshow"
DEFAULT_PHOTOS_DIR = "photos"
DEFAULT_DB_PATH = "data/ukukhumbula.db"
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
class Config:
    """Top-level application configuration."""

    display: DisplayConfig = field(default_factory=DisplayConfig)
    slideshow: SlideshowConfig = field(default_factory=SlideshowConfig)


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

    return Config(
        display=DisplayConfig(
            driver=driver,
            width=width,
            height=height,
            color_mode=color_mode,
        ),
        slideshow=slideshow,
    )
