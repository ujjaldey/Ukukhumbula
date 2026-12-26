"""Slideshow loop: read photos from the SQLite photo library and show them in rotation."""

from __future__ import annotations

import contextlib
import logging
import random
import sqlite3
import threading
from pathlib import Path

from .banner import render_no_photos
from .config import Config
from .display import Display
from .photo_library import (
    ensure_library,
    get_interval_minutes,
    increment_display_count,
    pick_next_photo,
)
from .photos import load_photo

log = logging.getLogger("ukukhumbula.slideshow")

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


def run_slideshow(
    display: Display,
    config: Config,
    stop: threading.Event,
    *,
    rng: random.Random | None = None,
    connection: sqlite3.Connection | None = None,
) -> int:
    """Show photos from the library until `stop` is set; return number shown.

    Each visible photo is picked from the library (random among the least-displayed),
    prepared at the panel size and shown; the display is then put to deep sleep while
    the photo stays visible until the next refresh. The interval comes from the DB
    `settings.interval_minutes`. The screen is always cleared and put back to sleep on
    exit (finish/interrupt/error).
    """
    slideshow = config.slideshow
    photo_size = (config.display.width, config.display.height)
    shown = 0
    display_touched = False
    failed_ids: set[int] = set()
    owns_connection = connection is None
    active = (
        ensure_library(slideshow.db_path, slideshow.photos_dir)
        if connection is None
        else connection
    )
    try:
        log.info(
            "slideshow: started (photos_dir=%s db=%s)",
            slideshow.photos_dir,
            slideshow.db_path,
        )
        while not stop.is_set():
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
            display_touched = True
            try:
                display.open()
                display.show(photo)
                display.sleep()
            except Exception as exc:
                log.error("slideshow: cannot show %s: %s", item.filename, exc)
                with contextlib.suppress(Exception):
                    display.close()
                if stop.wait(interval_seconds):
                    break
                continue
            count = increment_display_count(active, item.id)
            shown += 1
            log.info(
                "slideshow: showing %s (display_count=%d, interval=%g min)",
                item.filename,
                count,
                interval_minutes,
            )
            if stop.wait(interval_seconds):
                break
    finally:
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
