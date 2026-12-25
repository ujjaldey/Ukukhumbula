"""Logging setup: console output plus a daily rotating file log kept for 7 days."""

from __future__ import annotations

import contextlib
import logging
import os
import time
from collections.abc import Mapping
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path

LOG_RETENTION_DAYS = 7
# Today's active file + 6 daily backups = 7 days kept on disk.
LOG_BACKUP_COUNT = LOG_RETENTION_DAYS - 1
DEFAULT_LOG_DIR = "logs"
DEFAULT_LOG_FILE = "ukukhumbula.log"
LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"
LOG_SUFFIX = "%Y-%m-%d"


def log_file_from_env(env: Mapping[str, str] | None = None) -> Path:
    """Resolve the log file path from UKK_LOG_FILE or UKK_LOG_DIR (default logs/)."""
    env = os.environ if env is None else env
    explicit = env.get("UKK_LOG_FILE")
    if explicit:
        return Path(explicit)
    return Path(env.get("UKK_LOG_DIR", DEFAULT_LOG_DIR)) / DEFAULT_LOG_FILE


def prune_old_logs(
    log_file: str | Path,
    *,
    keep_days: int = LOG_RETENTION_DAYS,
    now: float | None = None,
) -> list[Path]:
    """Delete rotated log files older than `keep_days` days; returns removed paths."""
    path = Path(log_file)
    directory = path.parent
    if not directory.is_dir():
        return []
    cutoff = (time.time() if now is None else now) - keep_days * 86400
    prefix = path.name + "."
    removed: list[Path] = []
    for candidate in sorted(directory.glob(prefix + "*")):
        try:
            if candidate.is_file() and candidate.stat().st_mtime < cutoff:
                candidate.unlink()
                removed.append(candidate)
        except OSError:
            continue
    return removed


def setup_logging(
    log_file: str | Path | None = None,
    *,
    level: int = logging.INFO,
    keep_days: int = LOG_RETENTION_DAYS,
) -> Path:
    """Configure console + file logging and return the log file path.

    The running log rotates at local midnight. Only the last `keep_days` days are
    kept: the handler bounds the number of daily backups, and rotated files older
    than `keep_days` days are deleted on startup (covers gaps when the app was not
    running). Calling it again replaces the previous handlers.
    """
    path = Path(log_file) if log_file is not None else log_file_from_env()
    path.parent.mkdir(parents=True, exist_ok=True)

    root = logging.getLogger()
    for handler in list(root.handlers):
        root.removeHandler(handler)
        with contextlib.suppress(Exception):
            handler.close()

    formatter = logging.Formatter(LOG_FORMAT)

    console = logging.StreamHandler()
    console.setFormatter(formatter)
    root.addHandler(console)

    file_handler = TimedRotatingFileHandler(
        path,
        when="midnight",
        interval=1,
        backupCount=max(0, keep_days - 1),
        encoding="utf-8",
        delay=True,
    )
    file_handler.suffix = LOG_SUFFIX
    file_handler.setFormatter(formatter)
    root.addHandler(file_handler)
    root.setLevel(level)

    prune_old_logs(path, keep_days=keep_days)
    return path
