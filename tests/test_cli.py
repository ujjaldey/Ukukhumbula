"""Tests for the CLI entry point (run on macOS, no Pi needed)."""

from __future__ import annotations

import os
import platform
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

from ukukhumbula.cli import cli

PROJECT_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def _isolate_cli(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Use a temporary fast-banner config + log file for every CLI test."""
    config_file = tmp_path / "config.ini"
    config_file.write_text(
        "[display]\ndriver = epd5in65f\nwidth = 600\nheight = 448\nbanner_seconds = 0.01\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("UKK_CONFIG", str(config_file))
    log_file = tmp_path / "logs" / "ukukhumbula.log"
    monkeypatch.setenv("UKK_LOG_FILE", str(log_file))
    return log_file


def test_cli_logs_banner_lifecycle_in_simulate_mode(
    capsys: pytest.CaptureFixture[str], _isolate_cli: Path
) -> None:
    assert cli(["--simulate"]) == 0
    err = capsys.readouterr().err
    logged = _isolate_cli.read_text(encoding="utf-8")

    assert "Hello, World!" in err
    assert "Hello, World!" in logged
    assert f"host={platform.node()}" in logged
    assert f"python={sys.version.split()[0]}" in logged
    assert f"executable={sys.executable}" in logged
    assert "display=epd5in65f size=600x448 banner_seconds=0.01s" in logged
    assert "simulated display: opened epd5in65f (600x448)" in logged
    assert "simulated display: cleared screen" in logged
    assert "banner: showing for 0.01s on epd5in65f" in logged
    assert "banner: done; cleaning up display" in logged
    assert "simulated display: cleared screen and entered deep sleep" in logged


def test_cli_accepts_name_and_log_file_flag(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    log_file = tmp_path / "custom.log"
    assert cli(["--simulate", "--name", "Pi", "--log-file", str(log_file)]) == 0
    assert "Hello, Pi!" in capsys.readouterr().err
    assert "Hello, Pi!" in log_file.read_text(encoding="utf-8")


def test_cli_uses_config_flag(tmp_path: Path, _isolate_cli: Path) -> None:
    config_file = tmp_path / "other.ini"
    config_file.write_text(
        "[display]\ndriver = epd7in5b_V2\nwidth = 800\nheight = 480\nbanner_seconds = 0.01\n",
        encoding="utf-8",
    )
    assert cli(["--simulate", "--config", str(config_file)]) == 0
    logged = _isolate_cli.read_text(encoding="utf-8")
    assert "display=epd7in5b_V2 size=800x480 banner_seconds=0.01s" in logged
    assert "banner: done; cleaning up display" in logged


def test_cli_invalid_config_returns_2(tmp_path: Path, _isolate_cli: Path) -> None:
    bad_config = tmp_path / "bad.ini"
    bad_config.write_text("[display]\ndriver = epd5in65f\nwidth = oops\nheight = 448\n")
    assert cli(["--simulate", "--config", str(bad_config)]) == 2
    assert "invalid configuration" in _isolate_cli.read_text(encoding="utf-8")


@pytest.mark.parametrize("sig", [signal.SIGINT, signal.SIGTERM])
def test_cli_cleans_up_and_exits_zero_on_signal(tmp_path: Path, sig: int) -> None:
    config_file = tmp_path / "config.ini"
    config_file.write_text(
        "[display]\ndriver = epd5in65f\nwidth = 600\nheight = 448\nbanner_seconds = 30\n",
        encoding="utf-8",
    )
    log_file = tmp_path / "run.log"
    env = os.environ.copy()
    env["PYTHONPATH"] = str(PROJECT_ROOT / "src")
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "ukukhumbula",
            "--simulate",
            "--config",
            str(config_file),
            "--log-file",
            str(log_file),
        ],
        cwd=tmp_path,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                break
            if log_file.exists() and "banner: showing" in log_file.read_text(encoding="utf-8"):
                break
            time.sleep(0.02)
        assert proc.poll() is None, "app exited before the banner wait started"
        proc.send_signal(sig)
        _, err = proc.communicate(timeout=10)
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
    assert proc.returncode == 0
    assert "Traceback" not in err
    logged = log_file.read_text(encoding="utf-8")
    expected_name = signal.Signals(sig).name
    assert f"received {expected_name}; cleaning up and exiting" in logged
    assert "banner: interrupted; cleaning up display" in logged
    assert "simulated display: cleared screen and entered deep sleep" in logged
