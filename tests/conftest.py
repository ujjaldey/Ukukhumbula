"""Shared pytest fixtures."""

from __future__ import annotations

import contextlib
import logging
from collections.abc import Iterator

import pytest


@pytest.fixture(autouse=True)
def clean_logging_handlers() -> Iterator[None]:
    """Close and detach logging handlers after each test (prevents file-handle leaks)."""
    yield
    root = logging.getLogger()
    for handler in list(root.handlers):
        root.removeHandler(handler)
        with contextlib.suppress(Exception):
            handler.close()
