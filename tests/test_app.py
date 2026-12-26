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


def test_run_logs_and_shows_banner_then_cleans_up(
    caplog: pytest.LogCaptureFixture, recording_display
) -> None:
    config = Config(
        display=DisplayConfig(driver="epd7in5_V2", width=800, height=480, banner_seconds=0.01)
    )
    with caplog.at_level(logging.INFO, logger="ukukhumbula"):
        completed = run("Pi", config, display=recording_display)

    assert completed is True
    assert "Hello, Pi!" in caplog.text
    assert f"host={platform.node()}" in caplog.text
    assert "display=epd7in5_V2 size=800x480 banner_seconds=0.01s" in caplog.text
    assert recording_display.calls == ["open", "clear", "show", "close"]
    assert recording_display.images[0].size == (800, 480)
    assert recording_display.images[0].mode == "RGB"
