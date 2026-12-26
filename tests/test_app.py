"""Tests for the core application logic."""

from __future__ import annotations

import logging
import platform
import sys
import threading
from datetime import datetime
from pathlib import Path

import pytest
from PIL import Image

from ukukhumbula.app import greet, run, runtime_info
from ukukhumbula.config import Config, DisplayConfig, SlideshowConfig, WebConfig
from ukukhumbula.photo_library import (
    SETTING_BANNER_SECONDS,
    SETTING_SHOW_BANNER,
    SETTING_SLEEP_ENABLED,
    get_setting,
    open_library,
    set_setting,
)


def _midday() -> datetime:
    return datetime(2026, 1, 1, 12, 0)


class ScriptedStop(threading.Event):
    def __init__(self, on_wait) -> None:
        super().__init__()
        self._on_wait = on_wait
        self.waits = 0

    def wait(self, timeout: float | None = None) -> bool:
        self.waits += 1
        self._on_wait(self.waits)
        return super().wait(timeout)


def _make_config(
    tmp_path: Path, *, banner_seconds: float = 0.01, show_banner: bool = True
) -> Config:
    photos_dir = tmp_path / "photos"
    photos_dir.mkdir()
    Image.new("RGB", (40, 20), "red").save(photos_dir / "a.png")
    db_path = tmp_path / "data" / "ukukhumbula.db"
    connection = open_library(db_path)
    set_setting(connection, SETTING_BANNER_SECONDS, str(banner_seconds))
    set_setting(connection, SETTING_SHOW_BANNER, "1" if show_banner else "0")
    connection.close()
    return Config(
        display=DisplayConfig(width=32, height=16),
        slideshow=SlideshowConfig(photos_dir=str(photos_dir), db_path=str(db_path)),
    )


def test_greet_default() -> None:
    assert greet() == "Hello, World!"


def test_greet_uses_name() -> None:
    assert greet("Pi") == "Hello, Pi!"


def test_runtime_info_describes_runtime() -> None:
    info = runtime_info()
    assert f"host={platform.node()}" in info
    assert f"machine={platform.machine()}" in info
    assert f"python={sys.version.split()[0]}" in info
    assert f"executable={sys.executable}" in info


def test_run_shows_db_banner_then_slideshow_and_cleans_up(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, recording_display
) -> None:
    config = _make_config(tmp_path, banner_seconds=0.01)
    stop = ScriptedStop(lambda n: stop.set() if n >= 2 else None)

    with caplog.at_level(logging.INFO, logger="ukukhumbula"):
        result = run("Pi", config, stop=stop, display=recording_display, now_fn=_midday)

    assert result is None
    assert "Hello, Pi!" in caplog.text
    assert f"host={platform.node()}" in caplog.text
    assert "display=epd5in65f size=32x16 color_mode=auto" in caplog.text
    assert "banner: enabled for 0.01s" in caplog.text
    assert "banner: showing for 0.01s on epd5in65f" in caplog.text
    assert "banner: done; cleaning up display" in caplog.text
    assert (
        "slideshow: showing a.png (id=" in caplog.text
        and ", display_count=1, interval=1 min)" in caplog.text
    )
    # Banner: open -> clear -> show -> close, then slideshow: open -> show -> sleep;
    # full cleanup on stop: wake -> clear -> deep sleep.
    assert recording_display.calls == [
        "open",
        "clear",
        "show",
        "close",
        "open",
        "show",
        "sleep",
        "open",
        "close",
    ]
    assert len(recording_display.images) == 2
    assert recording_display.images[0].size == (32, 16)
    assert recording_display.images[1].size == (32, 16)


def test_run_skips_banner_when_disabled_in_db(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, recording_display
) -> None:
    config = _make_config(tmp_path, show_banner=False)
    stop = ScriptedStop(lambda n: stop.set() if n >= 1 else None)

    with caplog.at_level(logging.INFO, logger="ukukhumbula"):
        run("Pi", config, stop=stop, display=recording_display, now_fn=_midday)

    assert "banner: disabled in DB settings; skipping" in caplog.text
    assert "banner: showing" not in caplog.text
    assert recording_display.calls == ["open", "show", "sleep", "open", "close"]
    assert len(recording_display.images) == 1


def test_run_skips_banner_and_slideshow_when_interrupted_before_start(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, recording_display
) -> None:
    config = _make_config(tmp_path)
    stop = threading.Event()
    stop.set()
    with caplog.at_level(logging.INFO, logger="ukukhumbula"):
        run("Pi", config, stop=stop, display=recording_display, now_fn=_midday)
    assert recording_display.calls == []
    assert "banner: showing" not in caplog.text
    assert "slideshow: showing" not in caplog.text


def test_run_creates_first_run_db_and_uses_seeded_settings(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, recording_display
) -> None:
    photos_dir = tmp_path / "photos"
    photos_dir.mkdir()
    Image.new("RGB", (40, 20), "red").save(photos_dir / "a.png")
    db_path = tmp_path / "data" / "ukukhumbula.db"
    config = Config(
        display=DisplayConfig(width=32, height=16),
        slideshow=SlideshowConfig(photos_dir=str(photos_dir), db_path=str(db_path)),
    )
    stop = threading.Event()
    stop.set()

    with caplog.at_level(logging.INFO, logger="ukukhumbula"):
        run("Pi", config, stop=stop, display=recording_display, now_fn=_midday)

    assert db_path.is_file()
    assert "banner: enabled for 5s" in caplog.text
    assert "banner: interrupted before start; nothing to display" in caplog.text
    assert recording_display.calls == []
    connection = open_library(db_path)
    try:
        assert get_setting(connection, SETTING_BANNER_SECONDS) == "5.0"
        assert get_setting(connection, SETTING_SHOW_BANNER) == "1"
    finally:
        connection.close()


def test_run_shows_no_photos_message_after_banner(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, recording_display
) -> None:
    photos_dir = tmp_path / "photos"
    db_path = tmp_path / "data" / "ukukhumbula.db"
    connection = open_library(db_path)
    set_setting(connection, SETTING_BANNER_SECONDS, "0.01")
    set_setting(connection, SETTING_SHOW_BANNER, "1")
    connection.close()
    config = Config(
        display=DisplayConfig(width=32, height=16),
        slideshow=SlideshowConfig(photos_dir=str(photos_dir), db_path=str(db_path)),
    )
    stop = ScriptedStop(lambda n: stop.set() if n >= 2 else None)

    with caplog.at_level(logging.INFO, logger="ukukhumbula"):
        run("Pi", config, stop=stop, display=recording_display, now_fn=_midday)

    assert photos_dir.is_dir() and list(photos_dir.iterdir()) == []
    # Banner first (open/clear/show/close), then the no-photos message (open/show/sleep).
    assert recording_display.calls == [
        "open",
        "clear",
        "show",
        "close",
        "open",
        "show",
        "sleep",
        "open",
        "close",
    ]
    assert len(recording_display.images) == 2
    assert "no photos found - add photos" in caplog.text


def test_run_skips_banner_during_sleep_window_and_slideshow_waits(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, recording_display
) -> None:
    photos_dir = tmp_path / "photos"
    photos_dir.mkdir()
    Image.new("RGB", (40, 20), "red").save(photos_dir / "a.png")
    db_path = tmp_path / "data" / "ukukhumbula.db"
    connection = open_library(db_path)
    set_setting(connection, SETTING_BANNER_SECONDS, "0.01")
    set_setting(connection, SETTING_SHOW_BANNER, "1")
    set_setting(connection, SETTING_SLEEP_ENABLED, "1")
    connection.close()
    config = Config(
        display=DisplayConfig(width=32, height=16),
        slideshow=SlideshowConfig(photos_dir=str(photos_dir), db_path=str(db_path)),
    )
    sleep_time = datetime(2026, 1, 1, 2, 0)
    stop = ScriptedStop(lambda n: stop.set() if n >= 1 else None)

    with caplog.at_level(logging.INFO, logger="ukukhumbula"):
        run(
            "Pi",
            config,
            stop=stop,
            display=recording_display,
            now_fn=lambda: sleep_time,
        )

    assert recording_display.calls == ["open", "clear", "show", "sleep", "open", "close"]
    assert len(recording_display.images) == 1
    assert "banner: skipped during sleep mode (01:00-07:00); sleeping until 07:00" in caplog.text
    assert "sleep mode active (01:00-07:00 until 07:00); sleep screen at" in caplog.text
    assert stop.waits == 1


def test_run_starts_and_stops_web_server(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, recording_display
) -> None:
    config = _make_config(tmp_path)
    config = Config(
        display=config.display,
        slideshow=config.slideshow,
        web=WebConfig(host="127.0.0.1", port=0, hostname="frame.local"),
    )
    stop = threading.Event()
    stop.set()

    with caplog.at_level(logging.INFO, logger="ukukhumbula"):
        run(
            "Pi",
            config,
            stop=stop,
            display=recording_display,
            now_fn=_midday,
            web=True,
        )

    assert "web: UI listening on http://frame.local:" in caplog.text
    assert "web: UI stopped" in caplog.text


def test_run_forced_sleep_mode_skips_banner_and_shows_sleep_screen(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, recording_display
) -> None:
    config = _make_config(tmp_path)
    stop = ScriptedStop(lambda n: stop.set() if n >= 1 else None)

    with caplog.at_level(logging.INFO, logger="ukukhumbula"):
        run(
            "Pi",
            config,
            stop=stop,
            display=recording_display,
            now_fn=_midday,
            force_sleep=True,
        )

    assert recording_display.calls == ["open", "clear", "show", "sleep", "open", "close"]
    assert len(recording_display.images) == 1
    assert "banner: skipped (sleep mode requested)" in caplog.text
    assert "banner: showing" not in caplog.text
    assert "sleep mode active (forced sleep mode); sleep screen at" in caplog.text


def test_run_single_photo_skips_banner_and_slideshow(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, recording_display
) -> None:
    config = _make_config(tmp_path)
    stop = ScriptedStop(lambda n: stop.set() if n >= 1 else None)

    with caplog.at_level(logging.INFO, logger="ukukhumbula"):
        run(
            "Pi",
            config,
            stop=stop,
            display=recording_display,
            now_fn=_midday,
            photo_selector="a.png",
        )

    assert recording_display.calls == ["open", "show", "sleep", "open", "close"]
    assert len(recording_display.images) == 1
    assert "banner: skipped (single-photo mode: a.png)" in caplog.text
    assert "single-photo mode: showing a.png (id=1) forever; no slideshow" in caplog.text
    assert "slideshow: started" not in caplog.text
