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
    increment_display_count,
    pick_next_photo,
    resolve_photo,
)
from .photos import load_photo
from .sleep_screen import SleepScreenRenderer

log = logging.getLogger("ukukhumbula.slideshow")

NowProvider = Callable[[], datetime]

# When there are no visible photos, show the "No photos found" message this long
# (seconds) and then terminate the app cleanly.
NO_PHOTOS_MESSAGE_SECONDS = 30.0


def _cleanup_display(display: Display, *, fast: bool = False) -> None:
    """Reset the screen: clear + deep sleep, or fast deep-sleep without clear.

    On interrupt (`fast=True`) the panel is already asleep after showing a photo, so
    `close(clear=False)` is a no-op and the app exits immediately; if it is awake it
    just deep-sleeps without the slow full-screen clear refresh. Otherwise wake the
    panel and clear + deep-sleep.

    TODO(dev-fast-interrupt): the `fast=True` path is a TEMPORARY DEVELOPMENT SHORTCUT.
    When development is finished, restore the correct interruption cleanup: wake the
    panel, clear the screen and deep-sleep (no `fast` path), unless an explicit
    dev-only option asks for the quick exit.
    """
    if fast:
        # TODO(dev-fast-interrupt): temporary dev fast-interrupt path (no wake/clear);
        # replace with the full cleanup below once development is complete.
        try:
            display.close(clear=False)
        except Exception as exc:
            log.warning("slideshow: display cleanup failed: %s", exc)
        return
    try:
        display.open()
    except Exception as exc:
        log.warning("slideshow: could not wake display for cleanup: %s", exc)
        return
    try:
        display.close()
    except Exception as exc:
        log.warning("slideshow: display cleanup failed: %s", exc)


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
) -> tuple[bool, tuple[int, int] | None]:
    """Clear the screen and show the sleep text once; stay until sleep ends.

    A new random readable position is chosen every time sleep mode is entered
    (different from the previous sleep position when possible). Returns
    `(display_touched, shown_position)`.
    """
    now = clock()
    if force_sleep:
        description = "forced sleep mode"
        remaining: float | None = None
    else:
        schedule = get_sleep_schedule(connection)
        if not schedule.is_active(now):
            return False, None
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
        return True, position
    log.info(
        "slideshow: sleep mode active (%s); sleep screen at %s",
        description,
        position,
    )
    if force_sleep:
        stop.wait()
        return True, position
    if remaining is not None and remaining > 0 and stop.wait(remaining):
        return True, position
    log.info("slideshow: sleep mode ended; resetting and refreshing display")
    return True, position


def _show_single_photo(
    display: Display,
    config: Config,
    connection: sqlite3.Connection,
    stop: threading.Event,
    selector: str,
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
        except Exception as exc:
            log.error("single-photo: cannot show %s: %s", item.filename, exc)
            with contextlib.suppress(Exception):
                display.close()
            raise DisplayError(f"single-photo: cannot show {item.filename}: {exc}") from exc
        stop.wait()
        return True
    finally:
        if display_touched:
            _cleanup_display(display, fast=stop.is_set())


def run_single_photo(
    display: Display,
    config: Config,
    stop: threading.Event,
    selector: str,
    *,
    connection: sqlite3.Connection | None = None,
) -> bool:
    """Public entry: show one photo by DB id/filename forever until stopped."""
    owns_connection = connection is None
    active = (
        ensure_library(config.slideshow.db_path, config.slideshow.photos_dir)
        if connection is None
        else connection
    )
    try:
        return _show_single_photo(display, config, active, stop, selector)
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
    display_touched = False
    reset_after_sleep = False
    last_sleep_position: tuple[int, int] | None = None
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
    try:
        log.info(
            "slideshow: started (photos_dir=%s db=%s)",
            slideshow.photos_dir,
            slideshow.db_path,
        )
        while not stop.is_set():
            active_history.resize(get_photo_history_limit(active))
            schedule = get_sleep_schedule(active)
            if force_sleep or schedule.is_active(clock()):
                touched, last_sleep_position = _run_sleep_mode(
                    display,
                    config,
                    active,
                    stop,
                    clock,
                    rng,
                    force_sleep=force_sleep,
                    previous_position=last_sleep_position,
                )
                display_touched = display_touched or touched
                if stop.is_set():
                    break
                if not force_sleep and touched:
                    # First update after waking from the sleep window must reset/init
                    # and clear+refresh the panel before showing slideshow content.
                    reset_after_sleep = True
                continue
            interval_minutes = get_interval_minutes(active)
            interval_seconds = interval_minutes * 60.0
            item = pick_next_photo(active, rng=rng, exclude_ids=failed_ids)
            if item is None:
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
                if stop.wait(interval_seconds):
                    break
                continue
            active_history.add(HistoryEntry(item.id, item.filename, photo))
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
                if stop.wait(interval_seconds):
                    break
                continue
            increment_display_count(active, item.id)
            shown += 1
            if stop.wait(interval_seconds):
                break
    finally:
        if owns_history:
            active_history.clear()
        if owns_connection:
            active.close()
        if display_touched:
            # TODO(dev-fast-interrupt): fast=stop.is_set() skips wake+clear on
            # SIGINT/SIGTERM during development; restore full clear+sleep cleanup for
            # interruptions before the project leaves development.
            # Normal exit after the no-photos message timeout (stop not set) does the
            # full cleanup: wake, clear the screen, deep sleep, then terminate.
            _cleanup_display(display, fast=stop.is_set())
    return shown
