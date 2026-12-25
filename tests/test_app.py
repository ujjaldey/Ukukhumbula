"""Tests for the core application logic."""

from __future__ import annotations

import logging
import platform
import sys

import pytest

from ukukhumbula.app import greet, run, runtime_info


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


def test_run_logs_greeting_and_runtime_info(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO, logger="ukukhumbula"):
        run("Pi")
    assert "Hello, Pi!" in caplog.text
    assert f"host={platform.node()}" in caplog.text
