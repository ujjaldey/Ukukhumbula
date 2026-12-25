"""Tests for the hello-world boilerplate (run on macOS, no Pi needed)."""

from __future__ import annotations

import logging
import platform
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

from ukukhumbula.app import cli, greet


@pytest.fixture(autouse=True)
def _isolate_logging(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    log_file = tmp_path / "logs" / "ukukhumbula.log"
    monkeypatch.setenv("UKK_LOG_FILE", str(log_file))
    yield log_file
    root = logging.getLogger()
    for handler in list(root.handlers):
        root.removeHandler(handler)
        handler.close()


def test_greet_default() -> None:
    assert greet() == "Hello, World!"


def test_greet_uses_name() -> None:
    assert greet("Pi") == "Hello, Pi!"


def test_cli_prints_and_logs_greeting_and_runtime_info(
    capsys: pytest.CaptureFixture[str], _isolate_logging: Path
) -> None:
    assert cli([]) == 0
    err = capsys.readouterr().err
    logged = _isolate_logging.read_text(encoding="utf-8")

    assert "Hello, World!" in err
    assert "Hello, World!" in logged
    assert f"host={platform.node()}" in logged
    assert f"machine={platform.machine()}" in logged
    assert f"python={sys.version.split()[0]}" in logged
    assert f"executable={sys.executable}" in logged


def test_cli_accepts_name_and_log_file_flag(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    log_file = tmp_path / "custom.log"
    assert cli(["--name", "Pi", "--log-file", str(log_file)]) == 0
    assert "Hello, Pi!" in capsys.readouterr().err
    assert "Hello, Pi!" in log_file.read_text(encoding="utf-8")
