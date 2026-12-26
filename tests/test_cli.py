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
from PIL import Image

from ukukhumbula.cli import cli
from ukukhumbula.photo_library import (
    SETTING_BANNER_SECONDS,
    SETTING_SHOW_BANNER,
    SETTING_SLEEP_ENABLED,
    open_library,
    set_setting,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _config_text(tmp_path: Path, *, extra_display: str = "", extra_slideshow: str = "") -> str:
    return (
        "[display]\n"
        "driver = epd5in65f\nwidth = 600\nheight = 448\n"
        f"{extra_display}"
        "[slideshow]\n"
        f"photos_dir = {tmp_path / 'photos'}\n"
        f"db_path = {tmp_path / 'data' / 'ukukhumbula.db'}\n"
        f"{extra_slideshow}"
        "[web]\nhost = 127.0.0.1\nport = 0\n"
        "[heartbeat]\nenabled = false\npin = 22\n"
    )


def _seed_settings(db_path: Path, **values: str) -> None:
    merged = {SETTING_SLEEP_ENABLED: "0", **values}
    connection = open_library(db_path)
    try:
        for key, value in merged.items():
            set_setting(connection, key, value)
    finally:
        connection.close()


@pytest.fixture(autouse=True)
def _isolate_cli(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Use temporary config/photos/db/log paths and enable the banner in DB settings."""
    (tmp_path / "photos").mkdir()
    config_file = tmp_path / "config.ini"
    config_file.write_text(_config_text(tmp_path), encoding="utf-8")
    _seed_settings(
        tmp_path / "data" / "ukukhumbula.db",
        **{SETTING_BANNER_SECONDS: "0.01", SETTING_SHOW_BANNER: "1"},
    )
    monkeypatch.setenv("UKK_CONFIG", str(config_file))
    log_file = tmp_path / "logs" / "ukukhumbula.log"
    monkeypatch.setenv("UKK_LOG_FILE", str(log_file))
    monkeypatch.chdir(tmp_path)
    return log_file


@pytest.fixture(autouse=True)
def _stub_slideshow(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Skip the infinite slideshow loop for in-process CLI tests (subprocess tests run it)."""
    calls: list[str] = []

    def fake_slideshow(display, config, stop, **kwargs):
        calls.append("slideshow")
        return 0

    monkeypatch.setattr("ukukhumbula.app.run_slideshow", fake_slideshow)
    return calls


def test_cli_logs_banner_lifecycle_in_simulate_mode(
    capsys: pytest.CaptureFixture[str], _isolate_cli: Path, _stub_slideshow: list[str]
) -> None:
    assert cli(["--simulate"]) == 0
    err = capsys.readouterr().err
    logged = _isolate_cli.read_text(encoding="utf-8")

    assert "Hello, World!" in err
    assert "Hello, World!" in logged
    assert f"host={platform.node()}" in logged
    assert f"python={sys.version.split()[0]}" in logged
    assert f"executable={sys.executable}" in logged
    assert "display=epd5in65f size=600x448 color_mode=auto" in logged
    assert "banner: enabled for 0.01s" in logged
    assert "simulated display: opened epd5in65f (600x448, color_mode=auto)" in logged
    assert "simulated display: cleared screen" in logged
    assert "banner: showing for 0.01s on epd5in65f" in logged
    assert "banner: done; cleaning up display" in logged
    assert "simulated display: cleared screen and entered deep sleep" in logged
    assert _stub_slideshow == ["slideshow"]


def test_cli_first_run_seeds_banner_5s_and_sleep_defaults(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    _stub_slideshow: list[str],
) -> None:
    other = tmp_path / "fresh"
    other.mkdir()
    (other / "photos").mkdir()
    config_file = other / "config.ini"
    config_file.write_text(_config_text(other), encoding="utf-8")
    log_file = other / "run.log"

    assert (
        cli(
            [
                "--simulate",
                "--sleep-mode",
                "--config",
                str(config_file),
                "--log-file",
                str(log_file),
            ]
        )
        == 0
    )
    logged = log_file.read_text(encoding="utf-8")

    assert "Hello, World!" in capsys.readouterr().err
    assert "banner: skipped (sleep mode requested)" in logged
    assert "banner: showing" not in logged
    assert _stub_slideshow == ["slideshow"]
    connection = open_library(other / "data" / "ukukhumbula.db")
    try:
        rows = {
            str(row["key"]): str(row["value"])
            for row in connection.execute("SELECT key, value FROM settings")
        }
        assert rows[SETTING_SHOW_BANNER] == "1"
        assert rows[SETTING_BANNER_SECONDS] == "5.0"
        assert rows["sleep_enabled"] == "1"
        assert rows["sleep_start"] == "01:00"
        assert rows["sleep_end"] == "07:00"
    finally:
        connection.close()


def test_cli_accepts_name_and_log_file_flag(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    log_file = tmp_path / "custom.log"
    assert cli(["--simulate", "--name", "Pi", "--log-file", str(log_file)]) == 0
    assert "Hello, Pi!" in capsys.readouterr().err
    assert "Hello, Pi!" in log_file.read_text(encoding="utf-8")


def test_cli_uses_config_flag(tmp_path: Path, _isolate_cli: Path) -> None:
    other = tmp_path / "other"
    other.mkdir()
    (other / "photos").mkdir()
    _seed_settings(
        other / "data" / "ukukhumbula.db",
        **{SETTING_BANNER_SECONDS: "0.01", SETTING_SHOW_BANNER: "1"},
    )
    config_file = other / "other.ini"
    config_file.write_text(
        "[display]\ndriver = epd7in5b_V2\nwidth = 800\nheight = 480\n"
        "[slideshow]\n"
        f"photos_dir = {other / 'photos'}\n"
        f"db_path = {other / 'data' / 'ukukhumbula.db'}\n"
        "[web]\nhost = 127.0.0.1\nport = 0\n"
        "[heartbeat]\nenabled = false\n",
        encoding="utf-8",
    )
    assert cli(["--simulate", "--config", str(config_file), "--log-file", str(_isolate_cli)]) == 0
    logged = _isolate_cli.read_text(encoding="utf-8")
    assert "display=epd7in5b_V2 size=800x480 color_mode=auto" in logged
    assert "banner: showing for 0.01s on epd7in5b_V2" in logged
    assert "banner: done; cleaning up display" in logged


def test_cli_parse_special_modes() -> None:
    from ukukhumbula.cli import parse_args

    assert parse_args(["--sleep-mode"]).sleep_mode is True
    assert parse_args(["--sleep"]).sleep_mode is True
    assert parse_args(["--photo", "12"]).photo == "12"
    assert parse_args(["--photo", "sample.png"]).photo == "sample.png"
    assert parse_args([]).sleep_mode is False
    assert parse_args([]).photo is None
    with pytest.raises(SystemExit):
        parse_args(["--sleep-mode", "--photo", "1"])


def test_cli_refuses_second_instance_when_lock_held(
    tmp_path: Path,
    _isolate_cli: Path,
    _stub_slideshow: list[str],
    capsys: pytest.CaptureFixture[str],
) -> None:
    from ukukhumbula.instance_lock import InstanceLock

    lock_path = tmp_path / "data" / "ukukhumbula.lock"
    with InstanceLock(lock_path) as lock:
        assert lock.held is True
        assert cli(["--simulate"]) == 3
    capsys.readouterr()
    logged = _isolate_cli.read_text(encoding="utf-8")
    assert "another instance is already running" in logged
    assert f"pid {os.getpid()}" in logged
    assert _stub_slideshow == []


def test_cli_missing_single_photo_returns_1(
    _isolate_cli: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli(["--simulate", "--photo", "missing.png"]) == 1
    capsys.readouterr()
    logged = _isolate_cli.read_text(encoding="utf-8")
    assert "photo not found by id or filename: 'missing.png'" in logged


def test_cli_invalid_config_returns_2(tmp_path: Path, _isolate_cli: Path) -> None:
    bad_config = tmp_path / "bad.ini"
    bad_config.write_text("[display]\ndriver = epd5in65f\nwidth = oops\nheight = 448\n")
    assert cli(["--simulate", "--config", str(bad_config)]) == 2
    assert "invalid configuration" in _isolate_cli.read_text(encoding="utf-8")


def _spawn(tmp_path: Path, config_file: Path, log_file: Path) -> subprocess.Popen[str]:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(PROJECT_ROOT / "src")
    return subprocess.Popen(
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


def _wait_for_log(log_file: Path, proc: subprocess.Popen[str], marker: str) -> None:
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            break
        if log_file.exists() and marker in log_file.read_text(encoding="utf-8"):
            return
        time.sleep(0.02)
    assert proc.poll() is None, f"app exited before '{marker}' was logged"


def _finish(proc: subprocess.Popen[str]) -> str:
    try:
        _, err = proc.communicate(timeout=10)
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
    assert proc.returncode == 0
    assert "Traceback" not in err
    return err


@pytest.mark.parametrize("sig", [signal.SIGINT, signal.SIGTERM])
def test_cli_banner_cleans_up_and_exits_zero_on_signal(tmp_path: Path, sig: int) -> None:
    photos_dir = tmp_path / "photos"
    photos_dir.mkdir(exist_ok=True)
    db_file = tmp_path / "data" / "ukukhumbula.db"
    _seed_settings(db_file, **{SETTING_BANNER_SECONDS: "30", SETTING_SHOW_BANNER: "1"})
    config_file = tmp_path / "config.ini"
    config_file.write_text(_config_text(tmp_path), encoding="utf-8")
    log_file = tmp_path / "run.log"
    proc = _spawn(tmp_path, config_file, log_file)
    try:
        _wait_for_log(log_file, proc, "banner: showing")
        proc.send_signal(sig)
        _finish(proc)
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
    logged = log_file.read_text(encoding="utf-8")
    expected_name = signal.Signals(sig).name
    assert f"received {expected_name}; cleaning up and exiting" in logged
    assert "banner: interrupted; cleaning up display" in logged
    # Fast interrupt: sleep without the slow full clear refresh.
    assert "simulated display: entered deep sleep (image preserved, no clear)" in logged
    assert "simulated display: cleared screen and entered deep sleep" not in logged


def test_cli_runs_banner_then_slideshow_and_cleans_up_on_sigint(tmp_path: Path) -> None:
    photos_dir = tmp_path / "photos"
    photos_dir.mkdir(exist_ok=True)
    Image.new("RGB", (600, 448), "red").save(photos_dir / "sample.png")
    db_file = tmp_path / "data" / "ukukhumbula.db"
    _seed_settings(db_file, **{SETTING_BANNER_SECONDS: "0.01", SETTING_SHOW_BANNER: "1"})
    config_file = tmp_path / "config.ini"
    config_file.write_text(_config_text(tmp_path), encoding="utf-8")
    log_file = tmp_path / "run.log"
    proc = _spawn(tmp_path, config_file, log_file)
    try:
        _wait_for_log(log_file, proc, "slideshow: showing")
        proc.send_signal(signal.SIGINT)
        _finish(proc)
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
    logged = log_file.read_text(encoding="utf-8")
    assert logged.index("banner: done; cleaning up display") < logged.index("slideshow: started")
    assert (
        "slideshow: showing sample.png (id=" in logged
        and ", display_count=1, interval=1 min)" in logged
    )
    assert "received SIGINT; cleaning up and exiting" in logged
    assert "simulated display: entered deep sleep (image preserved)" in logged
    assert db_file.is_file()


def test_cli_slideshow_sigint_fast_exit_without_clear(tmp_path: Path) -> None:
    photos_dir = tmp_path / "photos"
    photos_dir.mkdir(exist_ok=True)
    Image.new("RGB", (600, 448), "blue").save(photos_dir / "sample.png")
    db_file = tmp_path / "data" / "ukukhumbula.db"
    _seed_settings(db_file, **{SETTING_SHOW_BANNER: "0"})
    config_file = tmp_path / "config.ini"
    config_file.write_text(_config_text(tmp_path), encoding="utf-8")
    log_file = tmp_path / "run.log"
    proc = _spawn(tmp_path, config_file, log_file)
    try:
        _wait_for_log(log_file, proc, "slideshow: showing")
        started = time.monotonic()
        proc.send_signal(signal.SIGINT)
        _finish(proc)
        elapsed = time.monotonic() - started
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
    logged = log_file.read_text(encoding="utf-8")
    assert elapsed < 1.0
    assert "simulated display: entered deep sleep (image preserved)" in logged
    assert "simulated display: cleared screen and entered deep sleep" not in logged
