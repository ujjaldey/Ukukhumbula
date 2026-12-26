"""Slideshow loop: read photos from the SQLite photo library and show them in rotation."""

from __future__ import annotations

import contextlib
import logging
import random
import sqlite3
import threading
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from .banner import render_no_photos
from .config import Config
from .display import Display, DisplayError
from .photo_history import HistoryEntry, PhotoHistory
from .photo_library import (
    PhotoSelectionError,
    ensure_library,
    get_interval_minutes,
    get_photo_history_limit,
    get_sleep_schedule,
    get_slideshow_order,
    increment_display_count,
    pick_next_photo,
    resolve_photo,
)
from .photos import load_photo
from .sleep_screen import SleepScreenRenderer
from .slideshow_control import SlideshowControl, WaitResult

log = logging.getLogger("ukukhumbula.slideshow")

NowProvider = Callable[[], datetime]

# When there are no visible photos, show the "No photos found" message this long
# (seconds) and then terminate the app cleanly.
NO_PHOTOS_MESSAGE_SECONDS = 300.0  # 5 minutes to allow uploading photos


def _cleanup_display(display: Display) -> None:
    """Always wake the panel, clear the screen to white and deep-sleep it."""
    try:
        display.open()
    except Exception as exc:
        log.warning("slideshow: could not wake display for cleanup: %s", exc)
        return
    try:
        display.close()
    except Exception as exc:
        log.warning("slideshow: display cleanup failed: %s", exc)


def _wait_interval_result(
    control: SlideshowControl | None, stop: threading.Event, seconds: float
) -> WaitResult:
    """Wait the slideshow interval; return why it ended."""
    if control is None:
        return WaitResult.STOP if stop.wait(seconds) else WaitResult.TIMEOUT
    control.set_phase("displaying")
    control.set_next_change_in(seconds)
    try:
        return control.wait_interval(seconds, stop)
    finally:
        control.clear_next_change()


def _wait_interval(control: SlideshowControl | None, stop: threading.Event, seconds: float) -> bool:
    """Wait the slideshow interval; return True when the app should stop."""
    return _wait_interval_result(control, stop, seconds) is WaitResult.STOP


def _show_requested_photo(
    display: Display,
    config: Config,
    connection: sqlite3.Connection,
    photo_id: int,
    history: PhotoHistory,
    control: SlideshowControl | None,
    interval_minutes: float,
) -> bool:
    """Immediately show a specific photo id (web 'Show now'), then normal schedule resumes."""
    photo_size = (config.display.width, config.display.height)
    try:
        item = resolve_photo(connection, str(photo_id))
    except PhotoSelectionError as exc:
        log.error("slideshow: requested photo not found: %s", exc)
        return False
    path = Path(config.slideshow.photos_dir) / item.filename
    try:
        photo = load_photo(path, photo_size)
    except Exception as exc:
        log.error("slideshow: cannot load requested %s: %s", item.filename, exc)
        return False
    history.add(HistoryEntry(item.id, item.filename, photo))
    if control is not None:
        control.set_mode("slideshow")
        control.set_phase("loading")
        control.set_current(item.id, item.filename)
    log.info(
        "slideshow: showing requested %s (id=%d, display_count=%d, interval=%g min)",
        item.filename,
        item.id,
        item.display_count + 1,
        interval_minutes,
    )
    try:
        display.open()
        display.show(photo)
        display.sleep()
    except Exception as exc:
        log.error("slideshow: cannot show requested %s: %s", item.filename, exc)
        with contextlib.suppress(Exception):
            display.close()
        return False
    if control is not None:
        control.set_phase("displaying")
    increment_display_count(connection, item.id)
    return True


def _display_history_entry(
    display: Display,
    entry: HistoryEntry,
    control: SlideshowControl | None,
) -> bool:
    """Show one history entry image and select it as the current photo."""
    if control is not None:
        control.set_mode("slideshow")
        control.set_phase("loading")
        control.set_current(entry.photo_id, entry.filename)
    try:
        display.open()
        display.show(entry.image)
        display.sleep()
    except Exception as exc:
        log.error("slideshow: cannot show history photo %s: %s", entry.filename, exc)
        with contextlib.suppress(Exception):
            display.close()
        return False
    if control is not None:
        control.set_phase("displaying")
    return True


def _show_previous_from_history(
    display: Display,
    history: PhotoHistory,
    control: SlideshowControl | None,
) -> bool:
    """Display the previous photo from FIFO history (or the same if only one).

    The history cursor tracks the currently displayed entry by index, so duplicate
    photos in history are navigated and highlighted one entry at a time.
    Returns True if a history photo was displayed.
    """
    entry = history.select_previous()
    if entry is None:
        log.info("slideshow: previous photo requested but history is empty")
        return False
    if not _display_history_entry(display, entry, control):
        return False
    log.info(
        "slideshow: showing previous %s (id=%d) from memory history",
        entry.filename,
        entry.photo_id,
    )
    return True


def _show_history_at_index(
    display: Display,
    history: PhotoHistory,
    index: int,
    control: SlideshowControl | None,
) -> bool:
    """Jump the history cursor to `index` (oldest -> newest) and show that photo."""
    entry = history.select_index(index)
    if entry is None:
        log.info("slideshow: history index %d is not available", index)
        return False
    if not _display_history_entry(display, entry, control):
        return False
    log.info("slideshow: showing history[%d] %s (id=%d)", index, entry.filename, entry.photo_id)
    return True


def _run_sleep_mode(
    display: Display,
    config: Config,
    connection: sqlite3.Connection,
    stop: threading.Event,
    clock: NowProvider,
    rng: random.Random | None,
    *,
    force_sleep: bool,
    previous_position: tuple[int, int] | None,
    control: SlideshowControl | None = None,
    wake_deadline: datetime | None = None,
) -> tuple[bool, tuple[int, int] | None, str]:
    """Clear the screen and show the sleep text once; stay until sleep ends.

    Sleep ends at the schedule's `sleep_end` time, or at `wake_deadline` when
    "sleep now" was requested outside the window. A new random readable position
    is chosen every time sleep mode is entered (different from the previous
    sleep position when possible). With a shared `control`, "wake up now"
    interrupts the wait. Returns `(display_touched, shown_position, result)`
    where result is "stop", "wake", "timeout" or "error".
    """
    now = clock()
    if force_sleep:
        description = "forced sleep mode"
        remaining: float | None = None
    elif wake_deadline is not None:
        remaining = max(0.0, (wake_deadline - now).total_seconds())
        if remaining <= 0:
            return False, None, "timeout"
        description = f"sleep now until {wake_deadline.strftime('%H:%M')}"
    else:
        schedule = get_sleep_schedule(connection)
        if not schedule.is_active(now):
            return False, None, "timeout"
        description = f"{schedule.label} until {schedule.end.strftime('%H:%M')}"
        remaining = schedule.seconds_until_end(now)
    renderer = SleepScreenRenderer(config.display, rng)
    image, position = renderer.render(previous_position)
    try:
        display.open()
        display.clear()
        display.show(image)
        display.sleep()
    except Exception as exc:
        log.error("slideshow: cannot show sleep screen: %s", exc)
        with contextlib.suppress(Exception):
            display.close()
        if stop.wait(60.0):
            return True, position, "stop"
        return True, position, "error"
    log.info(
        "slideshow: sleep mode active (%s); sleep screen at %s",
        description,
        position,
    )
    if control is not None:
        wait_result = control.wait_sleep(remaining, stop)
        if wait_result is WaitResult.STOP:
            return True, position, "stop"
        if wait_result is WaitResult.WAKE_NOW:
            log.info("slideshow: wake up now requested; waking immediately")
            return True, position, "wake"
        log.info("slideshow: sleep mode ended; resetting and refreshing display")
        return True, position, "timeout"
    if force_sleep:
        stop.wait()
        return True, position, "stop" if stop.is_set() else "timeout"
    if remaining is not None and remaining > 0 and stop.wait(remaining):
        return True, position, "stop"
    log.info("slideshow: sleep mode ended; resetting and refreshing display")
    return True, position, "timeout"


def _show_single_photo(
    display: Display,
    config: Config,
    connection: sqlite3.Connection,
    stop: threading.Event,
    selector: str,
    control: SlideshowControl | None = None,
) -> bool:
    """Show one selected photo (DB id or filename) forever until `stop`; no slideshow."""
    photo_size = (config.display.width, config.display.height)
    item = resolve_photo(connection, selector)
    path = Path(config.slideshow.photos_dir) / item.filename
    try:
        photo = load_photo(path, photo_size)
    except Exception as exc:
        raise PhotoSelectionError(
            f"cannot load selected photo {item.filename!r} (id={item.id}): {exc}"
        ) from exc
    if control is not None:
        control.set_mode("single_photo")
        control.set_phase("loading")
        control.set_current(item.id, item.filename)
    log.info("single-photo mode: showing %s (id=%d) forever; no slideshow", item.filename, item.id)
    display_touched = False
    try:
        if stop.is_set():
            return False
        display_touched = True
        try:
            display.open()
            display.show(photo)
            display.sleep()
            if control is not None:
                control.set_phase("displaying")
        except Exception as exc:
            log.error("single-photo: cannot show %s: %s", item.filename, exc)
            with contextlib.suppress(Exception):
                display.close()
            raise DisplayError(f"single-photo: cannot show {item.filename}: {exc}") from exc
        stop.wait()
        return True
    finally:
        if control is not None:
            control.set_phase("terminating")
            control.set_mode("idle")
        if display_touched:
            _cleanup_display(display)


def run_single_photo(
    display: Display,
    config: Config,
    stop: threading.Event,
    selector: str,
    *,
    connection: sqlite3.Connection | None = None,
    control: SlideshowControl | None = None,
) -> bool:
    """Public entry: show one photo by DB id/filename forever until stopped."""
    owns_connection = connection is None
    active = (
        ensure_library(config.slideshow.db_path, config.slideshow.photos_dir)
        if connection is None
        else connection
    )
    try:
        return _show_single_photo(display, config, active, stop, selector, control)
    finally:
        if owns_connection:
            active.close()


def run_slideshow(
    display: Display,
    config: Config,
    stop: threading.Event,
    *,
    rng: random.Random | None = None,
    connection: sqlite3.Connection | None = None,
    now_fn: NowProvider | None = None,
    force_sleep: bool = False,
    history: PhotoHistory | None = None,
    control: SlideshowControl | None = None,
) -> int:
    """Show photos from the library until `stop` is set; return number shown.

    Each visible photo is picked from the library (random among the least-displayed),
    prepared at the panel size and shown; the display is then put to deep sleep while
    the photo stays visible until the next refresh. The interval comes from the DB
    `settings.interval_minutes`. During the configured daily sleep window (or when
    `force_sleep` is True, e.g. `--sleep-mode`) it clears the screen and shows only a
    small sleep text once at a random readable position, staying until the sleep window
    ends (or `stop` is set; the whole text always fits on-screen). Every loaded photo
    is stored in a fixed-size FIFO in-memory `PhotoHistory` (limit from DB setting
    `photo_history_limit`) for rewinding previous photos. The screen is always cleaned
    up and put back to sleep on exit.
    """
    slideshow = config.slideshow
    photo_size = (config.display.width, config.display.height)
    shown = 0
    last_shown_id: int | None = None
    display_touched = False
    reset_after_sleep = False
    last_sleep_position: tuple[int, int] | None = None
    sleep_until: datetime | None = None
    awake_until: datetime | None = None
    failed_ids: set[int] = set()
    owns_connection = connection is None
    active = (
        ensure_library(slideshow.db_path, slideshow.photos_dir)
        if connection is None
        else connection
    )
    owns_history = history is None
    active_history = history if history is not None else PhotoHistory(0)
    active_history.resize(get_photo_history_limit(active))
    clock: NowProvider = now_fn if now_fn is not None else datetime.now
    if control is not None:
        control.set_mode("slideshow")
    try:
        log.info(
            "slideshow: started (photos_dir=%s db=%s)",
            slideshow.photos_dir,
            slideshow.db_path,
        )
        while not stop.is_set():
            active_history.resize(get_photo_history_limit(active))
            now = clock()
            schedule = get_sleep_schedule(active)
            if control is not None and not force_sleep:
                if control.take_wake_now():
                    if schedule.is_active(now):
                        awake_until = schedule.next_end(now)
                        log.info(
                            "slideshow: wake up now requested while awake; staying awake until %s",
                            awake_until.strftime("%H:%M"),
                        )
                    else:
                        log.info("slideshow: wake up now requested while awake; ignoring")
                if control.take_sleep_now():
                    sleep_until = schedule.next_end(now)
                    awake_until = None
                    log.info(
                        "slideshow: sleep now requested; sleeping until %s",
                        sleep_until.strftime("%H:%M"),
                    )
            if sleep_until is not None and now >= sleep_until:
                sleep_until = None
            if awake_until is not None and now >= awake_until:
                awake_until = None
            override_sleep = sleep_until is not None and now < sleep_until
            scheduled_sleep = schedule.is_active(now) and not (
                awake_until is not None and now < awake_until
            )
            if force_sleep or override_sleep or scheduled_sleep:
                if control is not None:
                    control.set_mode("sleep")
                    control.set_phase("sleeping")
                    control.set_current(None, None)
                touched, last_sleep_position, sleep_result = _run_sleep_mode(
                    display,
                    config,
                    active,
                    stop,
                    clock,
                    rng,
                    force_sleep=force_sleep,
                    previous_position=last_sleep_position,
                    control=None if force_sleep else control,
                    wake_deadline=sleep_until if override_sleep else None,
                )
                display_touched = display_touched or touched
                if stop.is_set() or sleep_result == "stop":
                    break
                if sleep_result == "error":
                    continue
                if control is not None:
                    control.set_mode("slideshow")
                if sleep_result == "wake":
                    sleep_until = None
                    now_after = clock()
                    fresh_schedule = get_sleep_schedule(active)
                    awake_until = (
                        fresh_schedule.next_end(now_after)
                        if fresh_schedule.is_active(now_after)
                        else None
                    )
                else:
                    sleep_until = None
                if not force_sleep and touched:
                    # First update after waking from sleep must reset/init and
                    # clear+refresh the panel before showing slideshow content.
                    reset_after_sleep = True
                continue
            interval_minutes = get_interval_minutes(active)
            interval_seconds = interval_minutes * 60.0
            if control is not None:
                control.set_phase("loading")
            favorites_only = control is not None and control.favorites_only_active()
            order = get_slideshow_order(active)
            after_photo_id = None
            if control is not None:
                current_id = control.status().get("current_photo_id")
                after_photo_id = int(current_id) if current_id is not None else None
            elif shown:
                after_photo_id = last_shown_id
            item = pick_next_photo(
                active,
                rng=rng,
                exclude_ids=failed_ids,
                favorites_only=favorites_only,
                order=order,
                after_photo_id=after_photo_id,
            )
            if item is None and favorites_only:
                log.info(
                    "slideshow: no visible favorite photos; ending favorites-only mode "
                    "and resuming normal slideshow"
                )
                if control is not None:
                    control.clear_favorites_only()
                favorites_only = False
                item = pick_next_photo(
                    active,
                    rng=rng,
                    exclude_ids=failed_ids,
                    order=order,
                    after_photo_id=after_photo_id,
                )
            if item is None:
                if control is not None:
                    control.set_mode("no_photos")
                    control.set_phase("no_photos")
                    control.set_current(None, None)
                log.info(
                    "slideshow: no photos found - add photos to %s to get started",
                    slideshow.photos_dir,
                )
                display_touched = True
                try:
                    display.open()
                    if reset_after_sleep:
                        display.clear()
                        reset_after_sleep = False
                    display.show(render_no_photos(photo_size))
                    display.sleep()
                except Exception as exc:
                    log.error("slideshow: cannot show no-photos message: %s", exc)
                    with contextlib.suppress(Exception):
                        display.close()
                if stop.wait(NO_PHOTOS_MESSAGE_SECONDS):
                    break
                log.info(
                    "slideshow: no photos found; clearing screen and exiting after %gs",
                    NO_PHOTOS_MESSAGE_SECONDS,
                )
                break
            path = Path(slideshow.photos_dir) / item.filename
            try:
                photo = load_photo(path, photo_size)
            except Exception as exc:
                log.error("slideshow: cannot load %s: %s", item.filename, exc)
                failed_ids.add(item.id)
                if _wait_interval(control, stop, interval_seconds):
                    break
                continue
            active_history.add(HistoryEntry(item.id, item.filename, photo))
            if control is not None:
                control.set_mode("slideshow")
                control.set_phase("loading")
                control.set_current(item.id, item.filename)
            log.info(
                "slideshow: showing %s (id=%d, display_count=%d, interval=%g min)",
                item.filename,
                item.id,
                item.display_count + 1,
                interval_minutes,
            )
            display_touched = True
            try:
                display.open()
                if reset_after_sleep:
                    display.clear()
                    reset_after_sleep = False
                display.show(photo)
                display.sleep()
            except Exception as exc:
                log.error("slideshow: cannot show %s: %s", item.filename, exc)
                with contextlib.suppress(Exception):
                    display.close()
                if _wait_interval(control, stop, interval_seconds):
                    break
                continue
            if control is not None:
                control.set_phase("displaying")
            increment_display_count(active, item.id)
            last_shown_id = item.id
            shown += 1
            while not stop.is_set():
                result = _wait_interval_result(control, stop, interval_seconds)
                if result is WaitResult.STOP:
                    break
                if result is WaitResult.PREVIOUS:
                    display_touched = True
                    _show_previous_from_history(display, active_history, control)
                    continue
                if result is WaitResult.SHOW_PHOTO:
                    requested_id = (
                        control.consume_show_photo_request() if control is not None else None
                    )
                    if requested_id is not None:
                        display_touched = True
                        _show_requested_photo(
                            display,
                            config,
                            active,
                            requested_id,
                            active_history,
                            control,
                            interval_minutes,
                        )
                    continue
                if result is WaitResult.SHOW_HISTORY:
                    target_index = control.consume_history_index() if control is not None else None
                    if target_index is not None:
                        display_touched = True
                        _show_history_at_index(display, active_history, target_index, control)
                    continue
                if result is WaitResult.FAVORITES_ONLY:
                    log.info("slideshow: favorites-only mode activated")
                    break
                if result is WaitResult.SLEEP_NOW:
                    sleep_until = get_sleep_schedule(active).next_end(clock())
                    awake_until = None
                    log.info(
                        "slideshow: sleep now requested; sleeping until %s",
                        sleep_until.strftime("%H:%M"),
                    )
                    break
                if result is WaitResult.WAKE_NOW:
                    log.info("slideshow: wake up now requested while awake; resuming slideshow")
                    break
                break
    finally:
        if control is not None:
            control.set_phase("terminating")
            control.set_mode("idle")
        if owns_history:
            active_history.clear()
        if owns_connection:
            active.close()
        if display_touched:
            # Always wake, clear the screen and deep-sleep on every exit path,
            # including SIGINT/SIGTERM interruptions and normal termination.
            _cleanup_display(display)
    return shown
