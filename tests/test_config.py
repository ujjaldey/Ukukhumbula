"""Tests for loading config.ini."""

from __future__ import annotations

from pathlib import Path

import pytest

from ukukhumbula.config import (
    Config,
    ConfigError,
    DisplayConfig,
    HeartbeatConfig,
    SlideshowConfig,
    WebConfig,
    config_path,
    load_config,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _write_config(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "config.ini"
    path.write_text(text, encoding="utf-8")
    return path


def test_shipped_config_selects_dev_panel_and_slideshow_defaults() -> None:
    cfg = load_config(PROJECT_ROOT / "config.ini")
    assert (cfg.display.driver, cfg.display.width, cfg.display.height) == (
        "epd7in3e",
        800,
        480,
    )
    assert cfg.display.color_mode == "auto"
    assert cfg.display.module == "waveshare_epd.epd7in3e"
    assert DisplayConfig() == DisplayConfig(
        driver="epd7in3e", width=800, height=480, color_mode="auto"
    )
    assert cfg.slideshow == SlideshowConfig(photos_dir="photos", db_path="data/ukukhumbula.db")
    assert WebConfig().port == 80
    assert cfg.web.host == "0.0.0.0" and cfg.web.hostname == ""
    assert 1 <= cfg.web.port <= 65535
    assert cfg.heartbeat == HeartbeatConfig(enabled=True, pin=22)


def test_load_config_valid_for_another_panel_and_slideshow(tmp_path: Path) -> None:
    path = _write_config(
        tmp_path,
        "[display]\n"
        "driver = epd7in5_V2\nwidth = 800\nheight = 480\n"
        "color_mode = mono\n"
        "[slideshow]\nphotos_dir = photos_custom\ndb_path = /tmp/ukk.db\n"
        "[web]\nhost = 127.0.0.1\nport = 9090\nhostname = photo-frame.local\n"
        "[heartbeat]\nenabled = false\npin = 22\n",
    )
    assert load_config(path) == Config(
        display=DisplayConfig(
            driver="epd7in5_V2",
            width=800,
            height=480,
            color_mode="mono",
        ),
        slideshow=SlideshowConfig(photos_dir="photos_custom", db_path="/tmp/ukk.db"),
        web=WebConfig(host="127.0.0.1", port=9090, hostname="photo-frame.local"),
        heartbeat=HeartbeatConfig(enabled=False, pin=22),
    )


def test_load_config_defaults_color_mode_and_optional_slideshow(tmp_path: Path) -> None:
    path = _write_config(tmp_path, "[display]\ndriver = epd7in5_V2\nwidth = 800\nheight = 480\n")
    cfg = load_config(path)
    assert cfg.display.color_mode == "auto"
    assert cfg.slideshow == SlideshowConfig()
    assert cfg.web == WebConfig()
    assert cfg.heartbeat == HeartbeatConfig()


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
        "[display]\ndriver = epd5in65f\nwidth = 600\nheight = 448\ncolor_mode = cmyk\n",
        "[display]\ndriver = epd5in65f\nwidth = 600\nheight = 448\n[slideshow]\nphotos_dir =\n",
        "[display]\ndriver = epd5in65f\nwidth = 600\nheight = 448\n[slideshow]\ndb_path =   \n",
        "[display]\ndriver = epd5in65f\nwidth = 600\nheight = 448\n[web]\nhost =\n",
        "[display]\ndriver = epd5in65f\nwidth = 600\nheight = 448\n[web]\nport = abc\n",
        "[display]\ndriver = epd5in65f\nwidth = 600\nheight = 448\n[web]\nport = 70000\n",
        "[display]\ndriver = epd5in65f\nwidth = 600\nheight = 448\n[web]\nhostname = http://x/\n",
        "[display]\ndriver = epd5in65f\nwidth = 600\nheight = 448\n[heartbeat]\nenabled = maybe\n",
        "[display]\ndriver = epd5in65f\nwidth = 600\nheight = 448\n[heartbeat]\npin = abc\n",
        "[display]\ndriver = epd5in65f\nwidth = 600\nheight = 448\n[heartbeat]\npin = 99\n",
        "[display]\ndriver = epd5in65f\nwidth = 600\nheight = 448\n[heartbeat]\npin = 18\n",
        "[display]\ndriver = epd5in65f\nwidth = 600\nheight = 448\n[heartbeat]\npin = 17\n",
        "[display]\ndriver = epd5in65f\nwidth = 600\nheight = 448\n[heartbeat]\npin = 25\n",
    ],
)
def test_load_config_rejects_invalid(tmp_path: Path, text: str) -> None:
    with pytest.raises(ConfigError):
        load_config(_write_config(tmp_path, text))


def test_web_base_url_uses_configured_or_auto_hostname(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("ukukhumbula.config.platform.node", lambda: "photo-frame")
    assert WebConfig().public_hostname() == "photo-frame.local"
    assert WebConfig().base_url() == "http://photo-frame.local/"
    assert WebConfig(port=8080, hostname="frame.lan").base_url() == "http://frame.lan:8080/"
    explicit = WebConfig(port=9090, hostname="frame.lan")
    assert explicit.public_hostname() == "frame.lan"
    assert explicit.base_url() == "http://frame.lan:9090/"
    assert WebConfig(port=80, hostname="frame.lan").base_url() == "http://frame.lan/"
    monkeypatch.setattr("ukukhumbula.config.platform.node", lambda: "frame.lan")
    assert WebConfig().public_hostname() == "frame.lan"


def test_load_config_missing_file(tmp_path: Path) -> None:
    with pytest.raises(ConfigError):
        load_config(tmp_path / "nope.ini")
