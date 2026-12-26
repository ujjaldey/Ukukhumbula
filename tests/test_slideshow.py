"""Tests for the slideshow loop."""

from __future__ import annotations

import logging
import random
import threading
from pathlib import Path

import pytest
from PIL import Image

from ukukhumbula.config import Config, DisplayConfig, SlideshowConfig
from ukukhumbula.photo_library import (
    SETTING_INTERVAL_MINUTES,
    list_photos,
    open_library,
    set_setting,
)
from ukukhumbula.slideshow import run_slideshow


class ScriptedStop(threading.Event):
    def __init__(self, on_wait=None) -> None:
        super().__init__()
        self._on_wait = on_wait
        self.waits = 0
        self.timeouts: list[float | None] = []

    def wait(self, timeout: float | None = None) -> bool:
        self.waits += 1
        self.timeouts.append(timeout)
        if self._on_wait is not None:
            self._on_wait(self.waits, self)
        return super().wait(timeout)


def _make_config(tmp_path: Path, names: tuple[str, ...] = ("a.png", "b.png", "c.png")) -> Config:
    photos_dir = tmp_path / "photos"
    photos_dir.mkdir(parents=True, exist_ok=True)
    for index, name in enumerate(names):
        Image.new("RGB", (80, 40), (index * 40 % 256, 60, 120)).save(photos_dir / name)
    return Config(
        display=DisplayConfig(width=32, height=16),
        slideshow=SlideshowConfig(
            photos_dir=str(photos_dir), db_path=str(tmp_path / "data" / "ukukhumbula.db")
        ),
    )


def _set_interval(config: Config, minutes: float) -> None:
    connection = open_library(config.slideshow.db_path)
    set_setting(connection, SETTING_INTERVAL_MINUTES, str(minutes))
    connection.close()


def test_first_run_creates_db_and_seeds_rows(
    tmp_path: Path, recording_display, caplog: pytest.LogCaptureFixture
) -> None:
    config = _make_config(tmp_path, names=("a.png", "b.png"))
    stop = ScriptedStop(lambda n, event: event.set() if n >= 1 else None)

    with caplog.at_level(logging.INFO, logger="ukukhumbula.slideshow"):
        shown = run_slideshow(recording_display, config, stop, rng=random.Random(1))

    assert shown == 1
    assert Path(config.slideshow.db_path).is_file()
    connection = open_library(config.slideshow.db_path)
    assert [photo.filename for photo in list_photos(connection)] == ["a.png", "b.png"]
    assert stop.timeouts == [60.0]  # default interval_minutes = 1 in DB settings
    assert recording_display.calls == ["open", "show", "sleep", "close_fast"]


def test_slideshow_shows_least_displayed_photos_and_cleans_up(
    tmp_path: Path, recording_display, caplog: pytest.LogCaptureFixture
) -> None:
    config = _make_config(tmp_path)
    _set_interval(config, 0.001)
    stop = ScriptedStop(lambda n, event: event.set() if n >= 3 else None)

    with caplog.at_level(logging.INFO, logger="ukukhumbula.slideshow"):
        shown = run_slideshow(recording_display, config, stop, rng=random.Random(7))

    assert shown == 3
    assert len(recording_display.images) == 3
    assert all(image.size == (32, 16) and image.mode == "RGB" for image in recording_display.images)
    assert recording_display.calls == (["open", "show", "sleep"] * 3) + ["close_fast"]
    connection = open_library(config.slideshow.db_path)
    assert [photo.display_count for photo in list_photos(connection)] == [1, 1, 1]
    assert "slideshow: started" in caplog.text
    assert "slideshow: showing" in caplog.text


def test_slideshow_uses_interval_minutes_from_db_settings(
    tmp_path: Path, recording_display
) -> None:
    config = _make_config(tmp_path, names=("a.png",))
    _set_interval(config, 2.5)
    stop = ScriptedStop(lambda n, event: event.set() if n >= 1 else None)

    run_slideshow(recording_display, config, stop)

    assert stop.timeouts == [150.0]


def test_slideshow_clears_screen_on_interrupt(tmp_path: Path, recording_display) -> None:
    config = _make_config(tmp_path, names=("a.png",))
    _set_interval(config, 5)
    stop = ScriptedStop(lambda n, event: event.set() if n >= 1 else None)

    shown = run_slideshow(recording_display, config, stop)

    assert shown == 1
    assert recording_display.calls == ["open", "show", "sleep", "close_fast"]


def test_slideshow_shows_no_photos_message_when_library_is_empty(
    tmp_path: Path, recording_display, caplog: pytest.LogCaptureFixture
) -> None:
    config = _make_config(tmp_path, names=())
    _set_interval(config, 0.001)
    stop = ScriptedStop(lambda n, event: event.set() if n >= 1 else None)

    with caplog.at_level(logging.INFO, logger="ukukhumbula.slideshow"):
        shown = run_slideshow(recording_display, config, stop)

    assert shown == 0
    assert recording_display.calls == ["open", "show", "sleep", "close_fast"]
    assert len(recording_display.images) == 1
    assert recording_display.images[0].size == (32, 16)
    assert recording_display.images[0].mode == "RGB"
    assert "no photos found - add photos" in caplog.text


def test_slideshow_no_photos_message_timeout_clears_screen_and_exits(
    tmp_path: Path, recording_display, caplog: pytest.LogCaptureFixture, monkeypatch
) -> None:
    config = _make_config(tmp_path, names=())
    _set_interval(config, 60)
    monkeypatch.setattr("ukukhumbula.slideshow.NO_PHOTOS_MESSAGE_SECONDS", 0.01)
    stop = threading.Event()

    with caplog.at_level(logging.INFO, logger="ukukhumbula.slideshow"):
        shown = run_slideshow(recording_display, config, stop)

    assert shown == 0
    # Message shown (open/show/sleep), then full cleanup: wake, clear, deep sleep.
    assert recording_display.calls == ["open", "show", "sleep", "open", "close"]
    assert len(recording_display.images) == 1
    assert "no photos found - add photos" in caplog.text
    assert "clearing screen and exiting after 0.01s" in caplog.text


def test_slideshow_skips_unreadable_photo(
    tmp_path: Path, recording_display, caplog: pytest.LogCaptureFixture
) -> None:
    config = _make_config(tmp_path, names=("good.png",))
    (Path(config.slideshow.photos_dir) / "bad.png").write_text("not an image")
    _set_interval(config, 0.001)
    stop = ScriptedStop(lambda n, event: event.set() if n >= 2 else None)

    with caplog.at_level(logging.INFO, logger="ukukhumbula.slideshow"):
        shown = run_slideshow(recording_display, config, stop, rng=random.Random(0))

    assert shown == 1
    assert "cannot load bad.png" in caplog.text
    connection = open_library(config.slideshow.db_path)
    counts = {photo.filename: photo.display_count for photo in list_photos(connection)}
    assert counts == {"bad.png": 0, "good.png": 1}
    assert len(recording_display.images) == 1


def test_slideshow_handles_display_error_and_cleans_up(
    tmp_path: Path, recording_display, caplog: pytest.LogCaptureFixture
) -> None:
    config = _make_config(tmp_path, names=("a.png",))
    _set_interval(config, 0.001)
    recording_display.fail_on = "show"
    stop = ScriptedStop(lambda n, event: event.set() if n >= 1 else None)

    with caplog.at_level(logging.INFO, logger="ukukhumbula.slideshow"):
        shown = run_slideshow(recording_display, config, stop)

    assert shown == 0
    assert "cannot show a.png" in caplog.text
    assert recording_display.calls == ["open", "close", "close_fast"]
    connection = open_library(config.slideshow.db_path)
    assert [photo.display_count for photo in list_photos(connection)] == [0]
