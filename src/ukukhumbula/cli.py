"""Command-line interface: parse arguments, configure logging, run the app."""

from __future__ import annotations

import argparse
import logging
import signal
import threading
from collections.abc import Sequence
from pathlib import Path

from .app import run
from .config import CONFIG_ENV_VAR, DEFAULT_CONFIG_FILE, ConfigError, load_config
from .display import DisplayError
from .instance_lock import InstanceAlreadyRunningError, InstanceLock
from .logging_setup import DEFAULT_LOG_DIR, DEFAULT_LOG_FILE, LOG_RETENTION_DAYS, setup_logging
from .photo_library import PhotoSelectionError
from .slideshow_control import SlideshowControl

log = logging.getLogger("ukukhumbula")


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        prog="ukukhumbula",
        description="Show a banner on a Waveshare e-Paper display (Raspberry Pi over SSH).",
    )
    parser.add_argument("--name", default="World", help="who to greet (default: World)")
    parser.add_argument(
        "--config",
        default=None,
        metavar="PATH",
        help=f"application config file (env: {CONFIG_ENV_VAR}, default {DEFAULT_CONFIG_FILE})",
    )
    parser.add_argument(
        "--simulate",
        action="store_true",
        help="use a simulated display (no SPI/GPIO access; logs the display lifecycle)",
    )
    parser.add_argument(
        "--log-file",
        default=None,
        metavar="PATH",
        help="running log file (env: UKK_LOG_FILE, default "
        f"{DEFAULT_LOG_DIR}/{DEFAULT_LOG_FILE}); rotates daily and keeps only "
        f"the last {LOG_RETENTION_DAYS} days",
    )
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--sleep-mode",
        "--sleep",
        dest="sleep_mode",
        action="store_true",
        help="run in sleep mode immediately: show only the sleep screen once "
        "(random text position, stays until stopped); skips banner/photos",
    )
    mode_group.add_argument(
        "--photo",
        default=None,
        metavar="ID_OR_FILENAME",
        help="show only one photo forever (DB photo id or filename in photos/); "
        "no slideshow, skips banner",
    )
    return parser.parse_args(argv)


def cli(argv: Sequence[str] | None = None) -> int:
    """Entry point: parse arguments, set up logging/config, show banner, clean up."""
    args = parse_args(argv)
    setup_logging(args.log_file)
    try:
        config = load_config(args.config)
    except ConfigError as exc:
        log.error("invalid configuration: %s", exc)
        return 2

    stop = threading.Event()
    control = SlideshowControl()
    lock = InstanceLock(Path(config.slideshow.db_path).with_suffix(".lock"))
    try:
        lock.acquire()
    except InstanceAlreadyRunningError as exc:
        log.warning("%s; exiting", exc)
        return 3

    received_signal: list[str] = []

    def _request_stop(signum: int, _frame: object) -> None:
        # Signal handlers can interrupt logging while it holds its lock; do not
        # log or call non-reentrant code here, just record and wake the loop.
        try:
            name = signal.Signals(signum).name
        except ValueError:
            name = str(signum)
        received_signal.append(name)
        stop.set()
        control.notify_all()

    try:
        previous_handlers = {
            sig: signal.signal(sig, _request_stop) for sig in (signal.SIGINT, signal.SIGTERM)
        }
        try:
            run(
                args.name,
                config,
                stop=stop,
                simulate=args.simulate,
                force_sleep=args.sleep_mode,
                photo_selector=args.photo,
                control=control,
                web=True,
                heartbeat=True,
            )
        except (DisplayError, PhotoSelectionError) as exc:
            log.error("%s", exc)
            return 1
        except Exception as exc:
            log.error("display failed: %s", exc)
            return 1
        finally:
            for sig, handler in previous_handlers.items():
                signal.signal(sig, handler)
            for name in received_signal:
                log.info("received %s; cleaning up and exiting", name)
        return 0
    finally:
        lock.release()
