"""Core application logic: log runtime details, show the banner, then the slideshow."""

from __future__ import annotations

import logging
import platform
import sys
import threading

from .banner import show_banner
from .config import Config
from .display import Display, create_display
from .photo_library import ensure_library, get_banner_seconds, get_show_banner
from .slideshow import run_slideshow

log = logging.getLogger("ukukhumbula")


def greet(name: str = "World") -> str:
    """Return the greeting for `name`."""
    return f"Hello, {name}!"


def runtime_info() -> str:
    """Describe where the code is running (host, machine, Python, executable)."""
    return (
        f"from host={platform.node()} machine={platform.machine()} "
        f"python={sys.version.split()[0]} executable={sys.executable}"
    )


def run(
    name: str,
    config: Config,
    *,
    stop: threading.Event | None = None,
    display: Display | None = None,
    simulate: bool = False,
) -> None:
    """Log runtime info, show the banner (if enabled), then run the slideshow.

    DB settings decide whether the banner is shown (`show_banner`), for how long
    (`banner_seconds`), and how often photos change (`interval_minutes`). The
    slideshow starts only after the banner has finished and cleaned up; the screen
    is always cleared and the panel put to sleep on exit.
    """
    log.info("%s", greet(name))
    log.info("%s", runtime_info())
    log.info(
        "display=%s size=%dx%d color_mode=%s",
        config.display.driver,
        config.display.width,
        config.display.height,
        config.display.color_mode,
    )
    log.info(
        "slideshow: photos_dir=%s db_path=%s",
        config.slideshow.photos_dir,
        config.slideshow.db_path,
    )
    stop_event = stop if stop is not None else threading.Event()
    active_display = (
        display if display is not None else create_display(config.display, simulate=simulate)
    )
    connection = ensure_library(config.slideshow.db_path, config.slideshow.photos_dir)
    try:
        if get_show_banner(connection):
            seconds = get_banner_seconds(connection)
            log.info("banner: enabled for %gs", seconds)
            show_banner(active_display, config.display, seconds, stop_event)
        else:
            log.info("banner: disabled in DB settings; skipping")
        if not stop_event.is_set():
            run_slideshow(active_display, config, stop_event, connection=connection)
    finally:
        connection.close()
