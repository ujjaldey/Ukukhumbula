"""Tests for the slideshow loop."""

from __future__ import annotations

import logging
import random
import threading
from datetime import datetime
from pathlib import Path

import pytest
from PIL import Image

from ukukhumbula.config import Config, DisplayConfig, SlideshowConfig
from ukukhumbula.photo_history import PhotoHistory
from ukukhumbula.photo_library import (
    SETTING_INTERVAL_MINUTES,
    PhotoSelectionError,
    ensure_library,
    list_photos,
    open_library,
    set_setting,
)
from ukukhumbula.slideshow import run_single_photo, run_slideshow


def _midday() -> datetime:
    return datetime(2026, 1, 1, 12, 0)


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
        shown = run_slideshow(recording_display, config, stop, rng=random.Random(1), now_fn=_midday)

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
        shown = run_slideshow(recording_display, config, stop, rng=random.Random(7), now_fn=_midday)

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

    run_slideshow(recording_display, config, stop, now_fn=_midday)

    assert stop.timeouts == [150.0]


def test_slideshow_clears_screen_on_interrupt(tmp_path: Path, recording_display) -> None:
    config = _make_config(tmp_path, names=("a.png",))
    _set_interval(config, 5)
    stop = ScriptedStop(lambda n, event: event.set() if n >= 1 else None)

    shown = run_slideshow(recording_display, config, stop, now_fn=_midday)

    assert shown == 1
    assert recording_display.calls == ["open", "show", "sleep", "close_fast"]


def test_slideshow_shows_no_photos_message_when_library_is_empty(
    tmp_path: Path, recording_display, caplog: pytest.LogCaptureFixture
) -> None:
    config = _make_config(tmp_path, names=())
    _set_interval(config, 0.001)
    stop = ScriptedStop(lambda n, event: event.set() if n >= 1 else None)

    with caplog.at_level(logging.INFO, logger="ukukhumbula.slideshow"):
        shown = run_slideshow(recording_display, config, stop, now_fn=_midday)

    assert shown == 0
    assert recording_display.calls == ["open", "show", "sleep", "close_fast"]
    assert len(recording_display.images) == 1
    assert recording_display.images[0].size == (32, 16)
    assert recording_display.images[0].mode == "RGB"
    assert "no photos found - add photos" in caplog.text


def test_slideshow_sleeps_during_sleep_window(
    tmp_path: Path, recording_display, caplog: pytest.LogCaptureFixture
) -> None:
    config = _make_config(tmp_path, names=("a.png",))
    sleep_time = datetime(2026, 1, 1, 2, 0)
    stop = ScriptedStop(lambda n, event: event.set() if n >= 1 else None)

    with caplog.at_level(logging.INFO, logger="ukukhumbula.slideshow"):
        shown = run_slideshow(recording_display, config, stop, now_fn=lambda: sleep_time)

    assert shown == 0
    # Sleep screen: open -> clear -> show small text -> deep sleep; then fast cleanup.
    assert recording_display.calls == ["open", "clear", "show", "sleep", "close_fast"]
    assert len(recording_display.images) == 1
    assert recording_display.images[0].size == (32, 16)
    assert stop.timeouts == [5 * 3600.0]  # sleeps until 07:00; location never changes
    assert len(recording_display.images) == 1
    assert "sleep mode active (01:00-07:00 until 07:00); sleep screen at" in caplog.text


class _ResumeEvent(threading.Event):
    """Simulated stop event that advances a fake clock then returns False once."""

    def __init__(self, clock, target_time: datetime) -> None:
        super().__init__()
        self.clock = clock
        self.target_time = target_time
        self.waits: list[float | None] = []

    def wait(self, timeout: float | None = None) -> bool:
        self.waits.append(timeout)
        if len(self.waits) == 1:
            self.clock["now"] = self.target_time
            return False
        self.set()
        return True


def test_slideshow_resumes_after_sleep_window(
    tmp_path: Path, recording_display, caplog: pytest.LogCaptureFixture
) -> None:
    config = _make_config(tmp_path, names=("a.png",))
    clock = {"now": datetime(2026, 1, 1, 2, 0)}
    stop = _ResumeEvent(clock, datetime(2026, 1, 1, 7, 0))

    with caplog.at_level(logging.INFO, logger="ukukhumbula.slideshow"):
        shown = run_slideshow(
            recording_display, config, stop, rng=random.Random(1), now_fn=lambda: clock["now"]
        )

    assert shown == 1
    assert stop.waits[0] == 5 * 3600.0
    assert stop.waits[1] == 60.0
    assert len(recording_display.images) == 2  # sleep screen, then photo
    # After sleep ends, first slideshow update resets (opens) + clears/refreshes
    # the display before showing the photo.
    assert recording_display.calls == [
        "open",
        "clear",
        "show",
        "sleep",
        "open",
        "clear",
        "show",
        "sleep",
        "close_fast",
    ]
    assert "sleep mode active (01:00-07:00 until 07:00); sleep screen at" in caplog.text
    assert "sleep mode ended; resetting and refreshing display" in caplog.text
    assert "slideshow: showing a.png (id=" in caplog.text


def test_slideshow_ignores_sleep_window_when_disabled(tmp_path: Path, recording_display) -> None:
    config = _make_config(tmp_path, names=("a.png",))
    _set_interval(config, 0.001)
    connection = open_library(config.slideshow.db_path)
    set_setting(connection, "sleep_enabled", "0")
    connection.close()
    sleep_time = datetime(2026, 1, 1, 2, 0)
    stop = ScriptedStop(lambda n, event: event.set() if n >= 1 else None)

    shown = run_slideshow(recording_display, config, stop, now_fn=lambda: sleep_time)

    assert shown == 1
    assert recording_display.calls == ["open", "show", "sleep", "close_fast"]


def test_forced_sleep_screen_is_shown_once_and_does_not_move(
    tmp_path: Path, recording_display, caplog: pytest.LogCaptureFixture
) -> None:
    config = _make_config(tmp_path, names=("a.png",))
    stop = ScriptedStop(lambda n, event: event.set() if n >= 1 else None)

    with caplog.at_level(logging.INFO, logger="ukukhumbula.slideshow"):
        shown = run_slideshow(
            recording_display,
            config,
            stop,
            rng=random.Random(3),
            now_fn=_midday,
            force_sleep=True,
        )

    assert shown == 0
    assert stop.timeouts == [None]  # stays shown until stopped; no periodic updates
    assert len(recording_display.images) == 1
    assert recording_display.calls == ["open", "clear", "show", "sleep", "close_fast"]
    assert "sleep mode active (forced sleep mode); sleep screen at" in caplog.text
    assert "sleep screen moved" not in caplog.text


def test_slideshow_records_loaded_photos_in_fifo_history(tmp_path: Path, recording_display) -> None:
    config = _make_config(tmp_path, names=("a.png", "b.png", "c.png"))
    _set_interval(config, 0.001)
    connection = open_library(config.slideshow.db_path)
    set_setting(connection, "photo_history_limit", "2")
    connection.close()
    history = PhotoHistory(10)
    stop = ScriptedStop(lambda n, event: event.set() if n >= 3 else None)

    shown = run_slideshow(
        recording_display,
        config,
        stop,
        rng=random.Random(7),
        now_fn=_midday,
        history=history,
    )

    assert shown == 3
    assert history.max_length == 2  # resized from DB setting each cycle
    assert len(history) == 2
    entries = history.entries()
    assert {entry.filename for entry in entries} <= {"a.png", "b.png", "c.png"}
    assert all(entry.image.size == (32, 16) for entry in entries)
    assert history.rewind(1) == entries[0]
    assert history.rewind(2) is None


def test_slideshow_history_disabled_when_limit_zero(tmp_path: Path, recording_display) -> None:
    config = _make_config(tmp_path, names=("a.png",))
    _set_interval(config, 0.001)
    connection = open_library(config.slideshow.db_path)
    set_setting(connection, "photo_history_limit", "0")
    connection.close()
    history = PhotoHistory(10)
    stop = ScriptedStop(lambda n, event: event.set() if n >= 1 else None)

    shown = run_slideshow(recording_display, config, stop, now_fn=_midday, history=history)

    assert shown == 1
    assert len(history) == 0
    assert history.max_length == 0


def test_single_photo_by_filename_and_id_shows_forever(
    tmp_path: Path, recording_display, caplog: pytest.LogCaptureFixture
) -> None:
    config = _make_config(tmp_path, names=("a.png", "b.png"))
    connection = ensure_library(config.slideshow.db_path, config.slideshow.photos_dir)
    try:
        items = {item.filename: item for item in list_photos(connection)}
    finally:
        connection.close()
    for selector in ("b.png", str(items["b.png"].id)):
        display = recording_display.__class__()
        stop = ScriptedStop(lambda n, event: event.set() if n >= 1 else None)
        connection = open_library(config.slideshow.db_path)
        try:
            with caplog.at_level(logging.INFO, logger="ukukhumbula.slideshow"):
                shown = run_single_photo(display, config, stop, selector, connection=connection)
        finally:
            connection.close()
        assert shown is True
        assert display.calls == ["open", "show", "sleep", "close_fast"]
        assert len(display.images) == 1
        assert display.images[0].size == (32, 16)
        assert f"single-photo mode: showing b.png (id={items['b.png'].id}) forever" in caplog.text
        assert items["b.png"].display_count == 0


def test_single_photo_missing_raises_selection_error(tmp_path: Path, recording_display) -> None:
    config = _make_config(tmp_path, names=("a.png",))
    stop = threading.Event()
    with pytest.raises(PhotoSelectionError, match="photo not found"):
        run_single_photo(recording_display, config, stop, "999", connection=None)
    with pytest.raises(PhotoSelectionError, match="photo not found"):
        run_single_photo(recording_display, config, stop, "nope.png", connection=None)


def test_slideshow_no_photos_message_timeout_clears_screen_and_exits(
    tmp_path: Path, recording_display, caplog: pytest.LogCaptureFixture, monkeypatch
) -> None:
    config = _make_config(tmp_path, names=())
    _set_interval(config, 60)
    monkeypatch.setattr("ukukhumbula.slideshow.NO_PHOTOS_MESSAGE_SECONDS", 0.01)
    stop = threading.Event()

    with caplog.at_level(logging.INFO, logger="ukukhumbula.slideshow"):
        shown = run_slideshow(recording_display, config, stop, now_fn=_midday)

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
        shown = run_slideshow(recording_display, config, stop, rng=random.Random(0), now_fn=_midday)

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
        shown = run_slideshow(recording_display, config, stop, now_fn=_midday)

    assert shown == 0
    assert "cannot show a.png" in caplog.text
    assert recording_display.calls == ["open", "close", "close_fast"]
    connection = open_library(config.slideshow.db_path)
    assert [photo.display_count for photo in list_photos(connection)] == [0]
