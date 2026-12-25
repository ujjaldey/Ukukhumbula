"""Tests for logging setup: console + file, rotation, 7-day retention, format."""

from __future__ import annotations

import logging
import os
import re
import time
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path

import pytest

from ukukhumbula.logging_setup import (
    LOG_BACKUP_COUNT,
    LOG_RETENTION_DAYS,
    log_file_from_env,
    prune_old_logs,
    setup_logging,
)


def test_log_file_from_env(tmp_path: Path) -> None:
    assert log_file_from_env({}).as_posix() == "logs/ukukhumbula.log"
    assert (
        log_file_from_env({"UKK_LOG_DIR": "/var/log/ukk"}).as_posix()
        == "/var/log/ukk/ukukhumbula.log"
    )
    explicit = tmp_path / "custom.log"
    assert log_file_from_env({"UKK_LOG_FILE": str(explicit), "UKK_LOG_DIR": "/ignored"}) == (
        explicit
    )


def test_setup_logging_writes_same_formatted_line_to_console_and_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    log_file = tmp_path / "logs" / "ukukhumbula.log"
    assert setup_logging(log_file) == log_file

    logging.getLogger("ukukhumbula.test").info("hello from the test")

    console_line = capsys.readouterr().err.strip()
    file_line = log_file.read_text(encoding="utf-8").strip()
    assert console_line == file_line
    assert "hello from the test" in file_line
    handlers = [h for h in logging.getLogger().handlers if isinstance(h, TimedRotatingFileHandler)]
    assert len(handlers) == 1
    assert handlers[0].when == "MIDNIGHT"
    assert handlers[0].backupCount == LOG_BACKUP_COUNT == LOG_RETENTION_DAYS - 1
    assert handlers[0].suffix == "%Y-%m-%d"


def test_log_format(tmp_path: Path) -> None:
    log_file = tmp_path / "format.log"
    setup_logging(log_file)

    logging.getLogger("ukukhumbula.test").info("formatted message")

    line = log_file.read_text(encoding="utf-8").strip()
    pattern = re.compile(
        r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z INFO\s+ukukhumbula\.test "
        r"\[\d+\] test_logging_setup:test_log_format:\d+ - formatted message$"
    )
    assert pattern.match(line), line


def test_setup_logging_replaces_previous_handlers(tmp_path: Path) -> None:
    first = tmp_path / "first.log"
    second = tmp_path / "second.log"
    setup_logging(first)
    setup_logging(second)

    logging.getLogger("ukukhumbula.test").info("to the second log")

    assert not first.exists()
    assert "to the second log" in second.read_text(encoding="utf-8")
    assert len(logging.getLogger().handlers) == 2  # one console + one file


def test_prune_old_logs_deletes_only_expired_backups(tmp_path: Path) -> None:
    log_file = tmp_path / "ukukhumbula.log"
    now = time.time()
    old = tmp_path / "ukukhumbula.log.2026-12-01"
    recent = tmp_path / "ukukhumbula.log.2026-12-24"
    unrelated = tmp_path / "other.log.2020-01-01"
    ages = {
        old: LOG_RETENTION_DAYS + 1,
        recent: LOG_RETENTION_DAYS - 1,
        unrelated: LOG_RETENTION_DAYS + 10,
    }
    for path, age_days in ages.items():
        path.write_text("x", encoding="utf-8")
        stamp = now - age_days * 86400
        os.utime(path, (stamp, stamp))

    removed = prune_old_logs(log_file, now=now)

    assert removed == [old]
    assert not old.exists()
    assert recent.exists()
    assert unrelated.exists()


def test_setup_logging_prunes_stale_backups_on_start(tmp_path: Path) -> None:
    log_file = tmp_path / "ukukhumbula.log"
    stale = tmp_path / "ukukhumbula.log.2026-11-01"
    stale.write_text("old", encoding="utf-8")
    stamp = time.time() - (LOG_RETENTION_DAYS + 1) * 86400
    os.utime(stale, (stamp, stamp))

    setup_logging(log_file)

    assert not stale.exists()
