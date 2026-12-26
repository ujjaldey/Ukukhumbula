"""Core application logic: log runtime details and show the banner on the display."""

from __future__ import annotations

import logging
import platform
import sys
import threading

from .banner import show_banner
from .config import Config
from .display import Display, create_display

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
) -> bool:
    """Log runtime info, show the banner and always clean up the display.

    Returns True if the banner stayed up for the full configured duration, False if
    interrupted or stopped.
    """
    log.info("%s", greet(name))
    log.info("%s", runtime_info())
    log.info(
        "display=%s size=%dx%d banner_seconds=%gs",
        config.display.driver,
        config.display.width,
        config.display.height,
        config.display.banner_seconds,
    )
    stop_event = stop if stop is not None else threading.Event()
    active_display = (
        display if display is not None else create_display(config.display, simulate=simulate)
    )
    return show_banner(active_display, config.display, stop_event)
