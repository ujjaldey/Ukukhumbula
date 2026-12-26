"""Shared pytest fixtures."""

from __future__ import annotations

import contextlib
import logging
from collections.abc import Iterator

import pytest
from PIL import Image


@pytest.fixture(autouse=True)
def clean_logging_handlers() -> Iterator[None]:
    """Close and detach logging handlers after each test (prevents file-handle leaks)."""
    yield
    root = logging.getLogger()
    for handler in list(root.handlers):
        root.removeHandler(handler)
        with contextlib.suppress(Exception):
            handler.close()


class RecordingDisplay:
    """In-memory Display double that records the call order and shown images."""

    def __init__(self) -> None:
        self.calls: list[str] = []
        self.images: list[Image.Image] = []
        self.fail_on: str | None = None

    def _record(self, method: str) -> None:
        if self.fail_on == method:
            raise RuntimeError(f"simulated failure in {method}")
        self.calls.append(method)

    def open(self) -> None:
        self._record("open")

    def clear(self) -> None:
        self._record("clear")

    def show(self, image: Image.Image) -> None:
        self._record("show")
        self.images.append(image.copy())

    def sleep(self) -> None:
        self._record("sleep")

    def close(self, *, clear: bool = True) -> None:
        self._record("close" if clear else "close_fast")


@pytest.fixture
def recording_display() -> RecordingDisplay:
    return RecordingDisplay()
