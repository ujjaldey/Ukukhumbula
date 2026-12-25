"""Core application logic: the greeting and runtime details this app reports."""

from __future__ import annotations

import logging
import platform
import sys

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


def run(name: str = "World") -> None:
    """Log the greeting and the runtime information."""
    log.info("%s", greet(name))
    log.info("%s", runtime_info())
