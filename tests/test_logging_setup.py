"""Tests for logging setup: console + file, daily rotation, 7-day retention."""

from __future__ import annotations

import logging
import os
import time
from collections.abc import Iterator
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


@pytest.fixture(autouse=True)
def _clean_handlers() -> Iterator[None]:
    yield
    root = logging.getLogger()
    for handler in list(root.handlers):
        root.removeHandler(handler)
        handler.close()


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


def test_setup_logging_writes_console_and_rotating_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    log_file = tmp_path / "logs" / "ukukhumbula.log"
    assert setup_logging(log_file) == log_file

    logging.getLogger("ukukhumbula.test").info("hello from the test")

    assert "hello from the test" in capsys.readouterr().err
    assert "hello from the test" in log_file.read_text(encoding="utf-8")
    handlers = [h for h in logging.getLogger().handlers if isinstance(h, TimedRotatingFileHandler)]
    assert len(handlers) == 1
    assert handlers[0].when == "MIDNIGHT"
    assert handlers[0].backupCount == LOG_BACKUP_COUNT == LOG_RETENTION_DAYS - 1
    assert handlers[0].suffix == "%Y-%m-%d"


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
