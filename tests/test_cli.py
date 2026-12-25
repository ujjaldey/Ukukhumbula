"""Tests for the CLI entry point (run on macOS, no Pi needed)."""

from __future__ import annotations

import platform
import sys
from pathlib import Path

import pytest

from ukukhumbula.cli import cli


@pytest.fixture(autouse=True)
def _isolate_logging(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    log_file = tmp_path / "logs" / "ukukhumbula.log"
    monkeypatch.setenv("UKK_LOG_FILE", str(log_file))
    return log_file


def test_cli_prints_and_logs_greeting_and_runtime_info(
    capsys: pytest.CaptureFixture[str], _isolate_logging: Path
) -> None:
    assert cli([]) == 0
    err = capsys.readouterr().err
    logged = _isolate_logging.read_text(encoding="utf-8")

    assert "Hello, World!" in err
    assert "Hello, World!" in logged
    assert f"host={platform.node()}" in logged
    assert f"python={sys.version.split()[0]}" in logged
    assert f"executable={sys.executable}" in logged


def test_cli_accepts_name_and_log_file_flag(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    log_file = tmp_path / "custom.log"
    assert cli(["--name", "Pi", "--log-file", str(log_file)]) == 0
    assert "Hello, Pi!" in capsys.readouterr().err
    assert "Hello, Pi!" in log_file.read_text(encoding="utf-8")
