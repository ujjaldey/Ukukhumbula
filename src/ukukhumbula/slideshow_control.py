"""Thread-safe control state shared between slideshow and web UI."""

from __future__ import annotations

import math
import threading
import time
from enum import Enum


class WaitResult(str, Enum):
    """Why a slideshow wait ended."""

    STOP = "stop"
    NEXT = "next"
    PREVIOUS = "previous"
    SHOW_PHOTO = "show_photo"
    SHOW_HISTORY = "show_history"
    FAVORITES_ONLY = "favorites_only"
    SLEEP_NOW = "sleep_now"
    WAKE_NOW = "wake_now"
    TIMEOUT = "timeout"


class SlideshowControl:
    """Shared pause/resume, next-photo and status state for the running app."""

    def __init__(self) -> None:
        self._condition = threading.Condition()
        self._paused = False
        self._advance = False
        self._previous_steps = 0
        self._show_photo_id: int | None = None
        self._history_index: int | None = None
        self._favorites_until: float | None = None
        self._favorites_requested = False
        self._next_change_deadline: float | None = None
        self._next_change_pause_started: float | None = None
        self._sleep_now = False
        self._wake_now = False
        self._mode = "idle"
        self._phase = "idle"
        self._current_id: int | None = None
        self._current_filename: str | None = None

    @property
    def paused(self) -> bool:
        with self._condition:
            return self._paused

    def pause(self) -> None:
        with self._condition:
            self._paused = True
            self._condition.notify_all()

    def resume(self) -> None:
        with self._condition:
            self._paused = False
            self._condition.notify_all()

    def toggle_pause(self) -> bool:
        with self._condition:
            self._paused = not self._paused
            self._condition.notify_all()
            return self._paused

    def request_next(self) -> None:
        """Ask the slideshow to advance to the next photo immediately."""
        with self._condition:
            self._advance = True
            self._condition.notify_all()

    def request_previous(self) -> None:
        """Ask the slideshow to show the previous photo (queued if clicked repeatedly)."""
        with self._condition:
            self._previous_steps += 1
            self._condition.notify_all()

    def request_show_photo(self, photo_id: int) -> None:
        """Ask the slideshow to display `photo_id` immediately (then continue schedule)."""
        with self._condition:
            self._show_photo_id = int(photo_id)
            self._condition.notify_all()

    def consume_show_photo_request(self) -> int | None:
        """Return and clear the pending show-now photo id, if any."""
        with self._condition:
            photo_id = self._show_photo_id
            self._show_photo_id = None
            return photo_id

    def request_history_index(self, index: int) -> None:
        """Ask the slideshow to move the history cursor to `index` and show it."""
        with self._condition:
            self._history_index = int(index)
            self._previous_steps = 0
            self._condition.notify_all()

    def consume_history_index(self) -> int | None:
        """Return and clear the pending history-index jump request, if any."""
        with self._condition:
            index = self._history_index
            self._history_index = None
            return index

    def request_favorites_only(self, duration_seconds: float) -> None:
        """Show only favorite photos for `duration_seconds`."""
        duration = float(duration_seconds)
        if duration <= 0:
            raise ValueError("favorites-only duration must be > 0")
        with self._condition:
            self._favorites_until = time.monotonic() + duration
            self._favorites_requested = True
            self._condition.notify_all()

    def clear_favorites_only(self) -> None:
        """End favorites-only slideshow mode immediately."""
        with self._condition:
            self._favorites_until = None
            self._favorites_requested = False

    def favorites_only_active(self) -> bool:
        """True while the in-memory favorites-only timer is active."""
        with self._condition:
            if self._favorites_until is None:
                return False
            if time.monotonic() >= self._favorites_until:
                self._favorites_until = None
                self._favorites_requested = False
                return False
            return True

    def set_next_change_in(self, seconds: float | None) -> None:
        """Set the countdown until the next slideshow refresh (or clear it)."""
        with self._condition:
            if seconds is None or seconds <= 0:
                self._next_change_deadline = None
            else:
                self._next_change_deadline = time.monotonic() + float(seconds)
            self._next_change_pause_started = None

    def clear_next_change(self) -> None:
        """Clear the next-slideshow countdown."""
        with self._condition:
            self._next_change_deadline = None
            self._next_change_pause_started = None

    def request_sleep_now(self) -> None:
        """Force sleep mode now; slideshow wakes at the configured sleep end time."""
        with self._condition:
            self._sleep_now = True
            self._wake_now = False
            self._condition.notify_all()

    def request_wake_now(self) -> None:
        """Wake immediately from sleep mode and resume the slideshow."""
        with self._condition:
            self._wake_now = True
            self._sleep_now = False
            self._condition.notify_all()

    def take_sleep_now(self) -> bool:
        with self._condition:
            value = self._sleep_now
            self._sleep_now = False
            return value

    def take_wake_now(self) -> bool:
        with self._condition:
            value = self._wake_now
            self._wake_now = False
            return value

    def wait_sleep(self, seconds: float | None, stop_event: threading.Event) -> WaitResult:
        """Wait while sleeping: returns WAKE_NOW, STOP, or TIMEOUT."""
        deadline = None if seconds is None else time.monotonic() + seconds
        with self._condition:
            while True:
                if stop_event.is_set():
                    return WaitResult.STOP
                if self._wake_now:
                    self._wake_now = False
                    return WaitResult.WAKE_NOW
                if self._sleep_now:
                    self._sleep_now = False
                if deadline is None:
                    self._condition.wait()
                    continue
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return WaitResult.TIMEOUT
                self._condition.wait(timeout=remaining)

    def notify_all(self) -> None:
        """Wake waiters (used when the stop event is set by a signal handler)."""
        with self._condition:
            self._condition.notify_all()

    def set_mode(self, mode: str) -> None:
        with self._condition:
            self._mode = mode

    def set_phase(self, phase: str) -> None:
        """Set lifecycle phase (initiating/loading/displaying/sleeping/terminating)."""
        with self._condition:
            self._phase = phase

    def set_current(self, photo_id: int | None, filename: str | None) -> None:
        with self._condition:
            self._current_id = photo_id
            self._current_filename = filename

    def status(self) -> dict[str, object]:
        with self._condition:
            now = time.monotonic()
            favorites_active = self._favorites_until is not None and now < self._favorites_until
            if self._favorites_until is not None and not favorites_active:
                self._favorites_until = None
                self._favorites_requested = False
            remaining = (
                max(0, int(math.ceil(self._favorites_until - now)))
                if favorites_active and self._favorites_until is not None
                else 0
            )
            next_change: int | None = None
            if self._next_change_deadline is not None:
                reference = (
                    self._next_change_pause_started
                    if self._paused and self._next_change_pause_started is not None
                    else now
                )
                next_change = max(0, int(math.ceil(self._next_change_deadline - reference)))
            return {
                "paused": self._paused,
                "mode": self._mode,
                "phase": self._phase,
                "current_photo_id": self._current_id,
                "current_filename": self._current_filename,
                "favorites_only": favorites_active,
                "favorites_only_remaining_seconds": remaining,
                "next_change_in_seconds": next_change,
            }

    def wait_interval(self, seconds: float | None, stop_event: threading.Event) -> WaitResult:
        """Wait up to `seconds` (None = forever), honoring pause/next/stop.

        Pause freezes the remaining interval; `request_next()` wakes immediately with
        `NEXT`; `stop_event` + `notify_all()` returns `STOP`.
        """
        deadline = None if seconds is None else time.monotonic() + seconds
        with self._condition:
            while True:
                if stop_event.is_set():
                    return WaitResult.STOP
                if self._advance:
                    self._advance = False
                    return WaitResult.NEXT
                if self._previous_steps > 0:
                    self._previous_steps -= 1
                    return WaitResult.PREVIOUS
                if self._show_photo_id is not None:
                    return WaitResult.SHOW_PHOTO
                if self._history_index is not None:
                    return WaitResult.SHOW_HISTORY
                if self._favorites_requested:
                    self._favorites_requested = False
                    return WaitResult.FAVORITES_ONLY
                if self._sleep_now:
                    self._sleep_now = False
                    return WaitResult.SLEEP_NOW
                if self._wake_now:
                    self._wake_now = False
                    return WaitResult.WAKE_NOW
                if self._paused:
                    paused_at = time.monotonic()
                    if self._next_change_deadline is not None:
                        self._next_change_pause_started = paused_at
                    try:
                        while (
                            self._paused
                            and not stop_event.is_set()
                            and not self._advance
                            and self._previous_steps == 0
                            and self._show_photo_id is None
                            and self._history_index is None
                            and not self._favorites_requested
                            and not self._sleep_now
                            and not self._wake_now
                        ):
                            self._condition.wait()
                    finally:
                        delta = time.monotonic() - paused_at
                        if deadline is not None:
                            deadline += delta
                        if self._next_change_deadline is not None:
                            self._next_change_deadline += delta
                        self._next_change_pause_started = None
                    continue
                if deadline is None:
                    self._condition.wait()
                    continue
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return WaitResult.TIMEOUT
                self._condition.wait(timeout=remaining)
