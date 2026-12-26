"""Tests for the thread-safe slideshow control shared with the web UI."""

from __future__ import annotations

import threading
import time

import pytest

from ukukhumbula.slideshow_control import SlideshowControl, WaitResult


def test_control_status_pause_resume_toggle() -> None:
    control = SlideshowControl()
    assert control.status() == {
        "paused": False,
        "mode": "idle",
        "phase": "idle",
        "current_photo_id": None,
        "current_filename": None,
        "favorites_only": False,
        "favorites_only_remaining_seconds": 0,
        "next_change_in_seconds": None,
    }
    control.pause()
    assert control.paused is True
    assert control.toggle_pause() is False
    assert control.resume() is None and control.paused is False
    control.set_mode("slideshow")
    control.set_phase("displaying")
    control.set_current(3, "photo.png")
    assert control.status()["mode"] == "slideshow"
    assert control.status()["phase"] == "displaying"
    assert control.status()["current_photo_id"] == 3
    assert control.status()["current_filename"] == "photo.png"


def test_wait_interval_timeout_and_stop() -> None:
    control = SlideshowControl()
    stop = threading.Event()
    assert control.wait_interval(0.01, stop) is WaitResult.TIMEOUT
    results: list[WaitResult] = []
    thread = threading.Thread(target=lambda: results.append(control.wait_interval(10, stop)))
    thread.start()
    time.sleep(0.03)
    stop.set()
    control.notify_all()
    thread.join(timeout=2)
    assert not thread.is_alive()
    assert results == [WaitResult.STOP]


def test_wait_interval_next_wakes_immediately() -> None:
    control = SlideshowControl()
    stop = threading.Event()
    results: list[WaitResult] = []
    thread = threading.Thread(target=lambda: results.append(control.wait_interval(10, stop)))
    thread.start()
    time.sleep(0.03)
    control.request_next()
    thread.join(timeout=2)
    assert not thread.is_alive()
    assert results == [WaitResult.NEXT]
    assert control.wait_interval(0.0, stop) is WaitResult.TIMEOUT


def test_wait_interval_pause_freezes_until_resumed_or_next() -> None:
    control = SlideshowControl()
    control.pause()
    stop = threading.Event()
    results: list[WaitResult] = []
    thread = threading.Thread(target=lambda: results.append(control.wait_interval(0.05, stop)))
    thread.start()
    time.sleep(0.12)
    assert thread.is_alive()  # paused: interval does not expire
    control.resume()
    thread.join(timeout=2)
    assert not thread.is_alive()
    assert results == [WaitResult.TIMEOUT]

    control.pause()
    results.clear()
    thread = threading.Thread(target=lambda: results.append(control.wait_interval(10, stop)))
    thread.start()
    time.sleep(0.03)
    assert thread.is_alive()
    control.request_next()
    thread.join(timeout=2)
    assert results == [WaitResult.NEXT]


def test_wait_interval_queues_repeated_previous_requests() -> None:
    control = SlideshowControl()
    stop = threading.Event()
    control.request_previous()
    control.request_previous()
    control.request_previous()
    assert control.wait_interval(0.01, stop) is WaitResult.PREVIOUS
    assert control.wait_interval(0.01, stop) is WaitResult.PREVIOUS
    assert control.wait_interval(0.01, stop) is WaitResult.PREVIOUS
    assert control.wait_interval(0.01, stop) is WaitResult.TIMEOUT


def test_wait_interval_previous_wakes_and_works_while_paused() -> None:
    control = SlideshowControl()
    stop = threading.Event()
    results: list[WaitResult] = []
    thread = threading.Thread(target=lambda: results.append(control.wait_interval(10, stop)))
    thread.start()
    time.sleep(0.03)
    control.request_previous()
    thread.join(timeout=2)
    assert results == [WaitResult.PREVIOUS]

    control.pause()
    results.clear()
    thread = threading.Thread(target=lambda: results.append(control.wait_interval(10, stop)))
    thread.start()
    time.sleep(0.03)
    control.request_previous()
    thread.join(timeout=2)
    assert results == [WaitResult.PREVIOUS]


def test_wait_interval_history_jump_wakes_and_consumes() -> None:
    control = SlideshowControl()
    stop = threading.Event()
    control.request_history_index(2)
    assert control.wait_interval(0.01, stop) is WaitResult.SHOW_HISTORY
    assert control.consume_history_index() == 2
    assert control.consume_history_index() is None
    control.pause()
    results: list[WaitResult] = []
    thread = threading.Thread(target=lambda: results.append(control.wait_interval(10, stop)))
    thread.start()
    time.sleep(0.03)
    control.request_history_index(0)
    thread.join(timeout=2)
    assert results == [WaitResult.SHOW_HISTORY]
    assert control.consume_history_index() == 0


def test_wait_interval_show_now_request_works_while_paused() -> None:
    control = SlideshowControl()
    stop = threading.Event()
    control.pause()
    results: list[WaitResult] = []
    thread = threading.Thread(target=lambda: results.append(control.wait_interval(10, stop)))
    thread.start()
    time.sleep(0.03)
    control.request_show_photo(42)
    thread.join(timeout=2)
    assert results == [WaitResult.SHOW_PHOTO]
    assert control.consume_show_photo_request() == 42
    assert control.consume_show_photo_request() is None


def test_next_change_countdown_and_pause_freeze() -> None:
    control = SlideshowControl()
    stop = threading.Event()
    control.set_next_change_in(10)
    status = control.status()
    assert 9 <= int(status["next_change_in_seconds"]) <= 10
    results: list[WaitResult] = []
    thread = threading.Thread(target=lambda: results.append(control.wait_interval(10, stop)))
    thread.start()
    time.sleep(0.02)
    control.pause()
    time.sleep(0.05)
    frozen = control.status()["next_change_in_seconds"]
    time.sleep(0.05)
    assert control.status()["next_change_in_seconds"] == frozen
    control.resume()
    control.request_next()
    thread.join(timeout=2)
    assert results == [WaitResult.NEXT]
    control.clear_next_change()
    assert control.status()["next_change_in_seconds"] is None


def test_favorites_only_timer_request_and_expiry() -> None:
    control = SlideshowControl()
    assert control.favorites_only_active() is False
    assert control.status()["favorites_only"] is False
    control.request_favorites_only(0.05)
    assert control.favorites_only_active() is True
    status = control.status()
    assert status["favorites_only"] is True
    assert 0 < int(status["favorites_only_remaining_seconds"]) <= 50
    assert control.wait_interval(0.01, threading.Event()) is WaitResult.FAVORITES_ONLY
    time.sleep(0.06)
    assert control.favorites_only_active() is False
    assert control.status()["favorites_only"] is False
    control.request_favorites_only(3600)
    assert control.favorites_only_active() is True
    assert 3000 < int(control.status()["favorites_only_remaining_seconds"]) <= 3600
    control.clear_favorites_only()
    assert control.favorites_only_active() is False


def test_wait_sleep_wakes_immediately_and_times_out() -> None:
    control = SlideshowControl()
    stop = threading.Event()
    results: list[WaitResult] = []
    thread = threading.Thread(target=lambda: results.append(control.wait_sleep(10, stop)))
    thread.start()
    time.sleep(0.03)
    assert thread.is_alive()
    control.request_wake_now()
    thread.join(timeout=2)
    assert results == [WaitResult.WAKE_NOW]
    assert control.wait_sleep(0.01, stop) is WaitResult.TIMEOUT


def test_control_wait_interval_sleep_now_and_wake_now() -> None:
    control = SlideshowControl()
    stop = threading.Event()
    results: list[WaitResult] = []
    thread = threading.Thread(target=lambda: results.append(control.wait_interval(10, stop)))
    thread.start()
    time.sleep(0.03)
    control.request_sleep_now()
    thread.join(timeout=2)
    assert results == [WaitResult.SLEEP_NOW]
    control.request_wake_now()
    assert control.wait_interval(0.01, stop) is WaitResult.WAKE_NOW


def test_control_wait_interval_forever_stop() -> None:
    control = SlideshowControl()
    stop = threading.Event()
    results: list[WaitResult] = []
    thread = threading.Thread(target=lambda: results.append(control.wait_interval(None, stop)))
    thread.start()
    time.sleep(0.03)
    assert thread.is_alive()
    stop.set()
    control.notify_all()
    thread.join(timeout=2)
    assert results == [WaitResult.STOP]


def test_control_invalid_pause_steps_not_applicable() -> None:
    assert issubclass(WaitResult, str)
    with pytest.raises(TypeError):
        SlideshowControl().wait_interval("bad", threading.Event())  # type: ignore[arg-type]
