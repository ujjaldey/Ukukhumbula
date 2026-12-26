"""Core application logic: log runtime details, show the banner, then the slideshow."""

from __future__ import annotations

import logging
import platform
import sys
import threading
from collections.abc import Callable
from datetime import datetime

from .banner import show_banner
from .config import Config
from .display import Display, create_display
from .heartbeat import HeartbeatLed
from .photo_history import PhotoHistory
from .photo_library import (
    ensure_library,
    get_banner_seconds,
    get_show_banner,
    get_sleep_schedule,
)
from .slideshow import NowProvider, run_single_photo, run_slideshow
from .slideshow_control import SlideshowControl
from .web_server import WebServer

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
    now_fn: NowProvider | None = None,
    force_sleep: bool = False,
    photo_selector: str | None = None,
    control: SlideshowControl | None = None,
    web: bool = False,
    heartbeat: bool = False,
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
    clock: Callable[[], datetime] = now_fn if now_fn is not None else datetime.now
    control_state: SlideshowControl | None
    if control is not None:
        control_state = control
    elif web:
        control_state = SlideshowControl()
    else:
        control_state = None
    if control_state is not None:
        control_state.set_phase("initiating")
    history = PhotoHistory(0)
    web_server: WebServer | None = None
    heartbeat_led: HeartbeatLed | None = None
    try:
        if web and control_state is not None:
            web_server = WebServer(config, control_state, history=history)
            web_server.start()
        if heartbeat:
            if simulate:
                if config.heartbeat.enabled:
                    log.info("heartbeat: simulated PWM LED on GPIO%d", config.heartbeat.pin)
            else:
                heartbeat_led = HeartbeatLed(config.heartbeat.pin, enabled=config.heartbeat.enabled)
                heartbeat_led.start()
        if force_sleep:
            log.info("banner: skipped (sleep mode requested)")
            if not stop_event.is_set():
                run_slideshow(
                    active_display,
                    config,
                    stop_event,
                    connection=connection,
                    now_fn=clock,
                    force_sleep=True,
                    control=control_state,
                    history=history,
                )
            return
        if photo_selector is not None:
            log.info("banner: skipped (single-photo mode: %s)", photo_selector)
            if not stop_event.is_set():
                run_single_photo(
                    active_display,
                    config,
                    stop_event,
                    photo_selector,
                    connection=connection,
                    control=control_state,
                )
            return
        if get_show_banner(connection):
            schedule = get_sleep_schedule(connection)
            current = clock()
            if schedule.is_active(current):
                log.info(
                    "banner: skipped during sleep mode (%s); sleeping until %s",
                    schedule.label,
                    schedule.end.strftime("%H:%M"),
                )
            else:
                seconds = get_banner_seconds(connection)
                log.info("banner: enabled for %gs", seconds)
                if control_state is not None:
                    control_state.set_mode("banner")
                show_banner(
                    active_display,
                    config.display,
                    seconds,
                    stop_event,
                    qr_data=config.web.base_url(),
                )
        else:
            log.info("banner: disabled in DB settings; skipping")
        if not stop_event.is_set():
            run_slideshow(
                active_display,
                config,
                stop_event,
                connection=connection,
                now_fn=clock,
                control=control_state,
                history=history,
            )
    finally:
        if control_state is not None:
            control_state.set_phase("terminating")
        if heartbeat_led is not None:
            heartbeat_led.stop()
        if web_server is not None:
            web_server.stop()
        history.clear()
        if control_state is not None:
            control_state.set_mode("idle")
        connection.close()
