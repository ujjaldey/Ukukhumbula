"""Core application logic: greeting, runtime details and selected display info."""

from __future__ import annotations

import logging
import platform
import sys

from .config import Config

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


def run(name: str, config: Config) -> None:
    """Log the greeting, runtime information and selected display config."""
    log.info("%s", greet(name))
    log.info("%s", runtime_info())
    log.info(
        "display=%s size=%dx%d",
        config.display.driver,
        config.display.width,
        config.display.height,
    )
