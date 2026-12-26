"""Tests for the bounded FIFO in-memory photo history."""

from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image

from ukukhumbula.photo_history import HistoryEntry, PhotoHistory
from ukukhumbula.photo_library import (
    DEFAULT_PHOTO_HISTORY_LIMIT,
    SETTING_PHOTO_HISTORY_LIMIT,
    ensure_library,
    get_photo_history_limit,
    get_setting,
    open_library,
    set_setting,
)


def _entry(photo_id: int) -> HistoryEntry:
    return HistoryEntry(
        photo_id=photo_id,
        filename=f"photo_{photo_id}.png",
        image=Image.new("RGB", (8, 4), (photo_id * 10, 0, 0)),
    )


def test_history_is_fixed_size_fifo_and_supports_rewind() -> None:
    history = PhotoHistory(3)
    for photo_id in range(1, 6):
        history.add(_entry(photo_id))

    assert history.max_length == 3
    assert len(history) == 3
    assert [entry.photo_id for entry in history.entries()] == [3, 4, 5]
    assert history.latest() is not None and history.latest().photo_id == 5
    assert history.rewind(1) is not None and history.rewind(1).photo_id == 4
    assert history.rewind(2) is not None and history.rewind(2).photo_id == 3
    assert history.rewind(3) is None
    assert history.rewind(10) is None


def test_history_resize_evicts_oldest_or_expands_capacity() -> None:
    history = PhotoHistory(4)
    for photo_id in range(1, 5):
        history.add(_entry(photo_id))

    history.resize(2)
    assert history.max_length == 2
    assert [entry.photo_id for entry in history.entries()] == [3, 4]

    history.resize(5)
    assert history.max_length == 5
    history.add(_entry(5))
    assert [entry.photo_id for entry in history.entries()] == [3, 4, 5]

    history.resize(0)
    assert history.max_length == 0
    assert len(history) == 0
    history.add(_entry(6))
    assert len(history) == 0


def test_history_cursor_tracks_duplicate_photos_by_index() -> None:
    history = PhotoHistory(4)
    history.add(_entry(1))
    history.add(_entry(2))
    history.add(_entry(2))  # same photo id appears twice in history
    assert history.current_index() == 2
    assert history.select_previous().photo_id == 2  # older duplicate at index 1
    assert history.current_index() == 1 and history.current().photo_id == 2
    assert history.select_previous().photo_id == 1
    assert history.current_index() == 0
    assert history.select_previous().photo_id == 1  # stays at oldest
    history.resize(2)  # evicts index 0-1, including current cursor
    assert history.current_index() is None


def test_history_validation_and_clear() -> None:
    with pytest.raises(ValueError, match="max_length"):
        PhotoHistory(-1)
    history = PhotoHistory(2)
    with pytest.raises(ValueError, match="steps"):
        history.rewind(0)
    history.add(_entry(1))
    history.clear()
    assert len(history) == 0
    assert history.latest() is None
    assert history.rewind(1) is None


def test_photo_history_limit_db_setting_default_and_validation(tmp_path: Path) -> None:
    db_path = tmp_path / "data" / "lib.db"
    connection = ensure_library(db_path, tmp_path / "photos")
    assert DEFAULT_PHOTO_HISTORY_LIMIT == 10
    assert get_setting(connection, SETTING_PHOTO_HISTORY_LIMIT) == "10"
    assert get_photo_history_limit(connection) == 10

    set_setting(connection, SETTING_PHOTO_HISTORY_LIMIT, "25")
    assert get_photo_history_limit(connection) == 25
    set_setting(connection, SETTING_PHOTO_HISTORY_LIMIT, "0")
    assert get_photo_history_limit(connection) == 0
    set_setting(connection, SETTING_PHOTO_HISTORY_LIMIT, "-5")
    assert get_photo_history_limit(connection) == 10
    set_setting(connection, SETTING_PHOTO_HISTORY_LIMIT, "abc")
    assert get_photo_history_limit(connection) == 10
    connection.close()
    reopened = open_library(db_path)
    set_setting(reopened, SETTING_PHOTO_HISTORY_LIMIT, "7")
    assert get_photo_history_limit(reopened) == 7
    reopened.close()
