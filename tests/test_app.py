"""Tests for the core application logic."""

from __future__ import annotations

import logging
import platform
import sys

import pytest

from ukukhumbula.app import greet, run, runtime_info
from ukukhumbula.config import Config, DisplayConfig


def test_greet_default() -> None:
    assert greet() == "Hello, World!"


def test_greet_uses_name() -> None:
    assert greet("Pi") == "Hello, Pi!"


def test_runtime_info_describes_runtime() -> None:
    info = runtime_info()
    assert f"host={platform.node()}" in info
    assert f"machine={platform.machine()}" in info
    assert f"python={sys.version.split()[0]}" in info
    assert f"executable={sys.executable}" in info


def test_run_logs_greeting_runtime_info_and_display(caplog: pytest.LogCaptureFixture) -> None:
    config = Config(display=DisplayConfig(driver="epd7in5_V2", width=800, height=480))
    with caplog.at_level(logging.INFO, logger="ukukhumbula"):
        run("Pi", config)
    assert "Hello, Pi!" in caplog.text
    assert f"host={platform.node()}" in caplog.text
    assert "display=epd7in5_V2 size=800x480" in caplog.text
