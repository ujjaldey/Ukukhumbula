"""Tests for loading config.ini."""

from __future__ import annotations

from pathlib import Path

import pytest

from ukukhumbula.config import (
    Config,
    ConfigError,
    DisplayConfig,
    config_path,
    load_config,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _write_config(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "config.ini"
    path.write_text(text, encoding="utf-8")
    return path


def test_shipped_config_selects_dev_panel() -> None:
    # config.ini is user-editable (e.g. banner_seconds may be changed while testing),
    # so only the panel selection defaults are asserted here.
    cfg = load_config(PROJECT_ROOT / "config.ini")
    assert (cfg.display.driver, cfg.display.width, cfg.display.height) == (
        "epd5in65f",
        600,
        448,
    )
    assert cfg.display.banner_seconds > 0
    assert cfg.display.module == "waveshare_epd.epd5in65f"


def test_load_config_valid_for_another_panel(tmp_path: Path) -> None:
    path = _write_config(
        tmp_path,
        "[display]\ndriver = epd7in5_V2\nwidth = 800\nheight = 480\nbanner_seconds = 12.5\n",
    )
    assert load_config(path) == Config(
        display=DisplayConfig(driver="epd7in5_V2", width=800, height=480, banner_seconds=12.5)
    )


def test_load_config_defaults_banner_seconds(tmp_path: Path) -> None:
    path = _write_config(tmp_path, "[display]\ndriver = epd7in5_V2\nwidth = 800\nheight = 480\n")
    assert load_config(path).display.banner_seconds == 5.0


def test_config_path_resolution(tmp_path: Path) -> None:
    explicit = tmp_path / "explicit.ini"
    env_path = str(tmp_path / "env.ini")
    assert config_path(None, {}) == Path("config.ini")
    assert config_path(None, {"UKK_CONFIG": env_path}) == Path(env_path)
    assert config_path(explicit, {"UKK_CONFIG": env_path}) == explicit


@pytest.mark.parametrize(
    "text",
    [
        "",
        "[other]\ndriver = epd5in65f\nwidth = 600\nheight = 448\n",
        "[display]\ndriver = ../evil\nwidth = 600\nheight = 448\n",
        "[display]\ndriver = epd5in65f\nwidth = abc\nheight = 448\n",
        "[display]\ndriver = epd5in65f\nwidth = 0\nheight = 448\n",
        "[display]\ndriver = epd5in65f\nwidth = 600\n",
        "[display]\ndriver = epd5in65f\nwidth = 600\nheight = 448\nbanner_seconds = 0\n",
        "[display]\ndriver = epd5in65f\nwidth = 600\nheight = 448\nbanner_seconds = -2\n",
        "[display]\ndriver = epd5in65f\nwidth = 600\nheight = 448\nbanner_seconds = abc\n",
    ],
)
def test_load_config_rejects_invalid(tmp_path: Path, text: str) -> None:
    with pytest.raises(ConfigError):
        load_config(_write_config(tmp_path, text))


def test_load_config_missing_file(tmp_path: Path) -> None:
    with pytest.raises(ConfigError):
        load_config(tmp_path / "nope.ini")
