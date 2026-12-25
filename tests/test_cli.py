"""Tests for the CLI entry point (run on macOS, no Pi needed)."""

from __future__ import annotations

import platform
import sys
from pathlib import Path

import pytest

from ukukhumbula.cli import cli


@pytest.fixture(autouse=True)
def _isolate_cli(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Use a temporary config + log file for every CLI test."""
    config_file = tmp_path / "config.ini"
    config_file.write_text(
        "[display]\ndriver = epd5in65f\nwidth = 600\nheight = 448\n", encoding="utf-8"
    )
    monkeypatch.setenv("UKK_CONFIG", str(config_file))
    log_file = tmp_path / "logs" / "ukukhumbula.log"
    monkeypatch.setenv("UKK_LOG_FILE", str(log_file))
    return log_file


def test_cli_prints_and_logs_greeting_runtime_info_and_display(
    capsys: pytest.CaptureFixture[str], _isolate_cli: Path
) -> None:
    assert cli([]) == 0
    err = capsys.readouterr().err
    logged = _isolate_cli.read_text(encoding="utf-8")

    assert "Hello, World!" in err
    assert "Hello, World!" in logged
    assert f"host={platform.node()}" in logged
    assert f"python={sys.version.split()[0]}" in logged
    assert f"executable={sys.executable}" in logged
    assert "display=epd5in65f size=600x448" in logged


def test_cli_accepts_name_and_log_file_flag(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    log_file = tmp_path / "custom.log"
    assert cli(["--name", "Pi", "--log-file", str(log_file)]) == 0
    assert "Hello, Pi!" in capsys.readouterr().err
    assert "Hello, Pi!" in log_file.read_text(encoding="utf-8")


def test_cli_uses_config_flag(tmp_path: Path, _isolate_cli: Path) -> None:
    config_file = tmp_path / "other.ini"
    config_file.write_text(
        "[display]\ndriver = epd7in5b_V2\nwidth = 800\nheight = 480\n", encoding="utf-8"
    )
    assert cli(["--config", str(config_file)]) == 0
    assert "display=epd7in5b_V2 size=800x480" in _isolate_cli.read_text(encoding="utf-8")


def test_cli_invalid_config_returns_2(tmp_path: Path, _isolate_cli: Path) -> None:
    bad_config = tmp_path / "bad.ini"
    bad_config.write_text("[display]\ndriver = epd5in65f\nwidth = oops\nheight = 448\n")
    assert cli(["--config", str(bad_config)]) == 2
    assert "invalid configuration" in _isolate_cli.read_text(encoding="utf-8")
