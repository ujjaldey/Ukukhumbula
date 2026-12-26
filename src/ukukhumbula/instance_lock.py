"""Single-instance lock (POSIX advisory file lock) to prevent parallel app runs."""

from __future__ import annotations

import fcntl
import os
from pathlib import Path


class InstanceAlreadyRunningError(RuntimeError):
    """Raised when another application instance already holds the lock."""


class InstanceLock:
    """Non-blocking exclusive lock on a file; released automatically on crash/exit."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self._fd: int | None = None

    @property
    def held(self) -> bool:
        return self._fd is not None

    def acquire(self) -> None:
        """Acquire the lock or raise InstanceAlreadyRunningError with the owner's pid."""
        if self._fd is not None:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o644)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            owner_pid = os.read(fd, 64).decode("ascii", errors="ignore").strip()
            os.close(fd)
            owner = f" (pid {owner_pid})" if owner_pid else ""
            raise InstanceAlreadyRunningError(
                f"another instance is already running{owner} (lock: {self.path})"
            ) from exc
        except OSError:
            os.close(fd)
            raise
        os.ftruncate(fd, 0)
        os.write(fd, f"{os.getpid()}\n".encode("ascii"))
        self._fd = fd

    def release(self) -> None:
        """Release the lock if held (idempotent); the lock file is kept for reuse."""
        if self._fd is None:
            return
        fd = self._fd
        self._fd = None
        try:
            fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)

    def __enter__(self) -> InstanceLock:
        self.acquire()
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.release()
