"""Tests for the single-instance lock."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from ukukhumbula.instance_lock import InstanceAlreadyRunningError, InstanceLock


def test_lock_prevents_second_instance_and_releases(tmp_path: Path) -> None:
    lock_path = tmp_path / "data" / "ukukhumbula.lock"
    first = InstanceLock(lock_path)
    second = InstanceLock(lock_path)

    first.acquire()
    assert first.held is True
    assert lock_path.read_text(encoding="utf-8").strip() == str(os.getpid())

    with pytest.raises(
        InstanceAlreadyRunningError, match="another instance is already running"
    ) as info:
        second.acquire()
    assert f"pid {os.getpid()}" in str(info.value)
    assert str(lock_path) in str(info.value)
    assert second.held is False

    first.release()
    assert first.held is False
    second.acquire()
    assert second.held is True
    second.release()
    # release is idempotent; lock file is kept for reuse
    second.release()
    assert lock_path.exists()


def test_lock_context_manager(tmp_path: Path) -> None:
    lock_path = tmp_path / "ukukhumbula.lock"
    with InstanceLock(lock_path) as lock:
        assert lock.held is True
        with pytest.raises(InstanceAlreadyRunningError):
            InstanceLock(lock_path).acquire()
    assert lock.held is False
    with InstanceLock(lock_path) as lock2:
        assert lock2.held is True
