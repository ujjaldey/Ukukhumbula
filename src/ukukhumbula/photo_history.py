"""Bounded FIFO in-memory history of loaded photos (for rewinding previous images)."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

from PIL import Image


@dataclass(frozen=True)
class HistoryEntry:
    """One loaded photo kept in memory."""

    photo_id: int
    filename: str
    image: Image.Image


class PhotoHistory:
    """Fixed-size FIFO list of recently loaded photos.

    New photos are appended at the newest end; once `max_length` is reached the oldest
    entry is evicted automatically (FIFO). A `max_length` of 0 disables history.
    """

    def __init__(self, max_length: int) -> None:
        self._entries: deque[HistoryEntry] = deque(maxlen=0)
        self._cursor: int | None = None
        self.resize(max_length)

    @property
    def max_length(self) -> int:
        return int(self._entries.maxlen or 0)

    def resize(self, max_length: int) -> None:
        """Set capacity (>= 0); shrinking evicts the oldest entries immediately."""
        if max_length < 0:
            raise ValueError(f"history max_length must be >= 0, got {max_length}")
        old_length = len(self._entries)
        entries = list(self._entries)[-max_length:] if max_length > 0 else []
        evicted = old_length - len(entries)
        if self._cursor is not None:
            self._cursor -= evicted
            if self._cursor < 0 or not entries:
                self._cursor = None
            elif self._cursor >= len(entries):
                self._cursor = len(entries) - 1
        self._entries = deque(entries, maxlen=max_length)

    def add(self, entry: HistoryEntry) -> None:
        """Append a newly loaded photo (FIFO evicts the oldest when full)."""
        if self.max_length == 0:
            return
        self._entries.append(entry)
        self._cursor = len(self._entries) - 1

    def __len__(self) -> int:
        return len(self._entries)

    def entries(self) -> tuple[HistoryEntry, ...]:
        """All entries oldest -> newest."""
        return tuple(self._entries)

    def latest(self) -> HistoryEntry | None:
        return self._entries[-1] if self._entries else None

    def current_index(self) -> int | None:
        """Index (oldest -> newest) of the photo currently shown from history."""
        return self._cursor

    def current(self) -> HistoryEntry | None:
        if self._cursor is None or not self._entries:
            return None
        return self._entries[self._cursor]

    def select_index(self, index: int) -> HistoryEntry | None:
        """Show the entry at history index (oldest -> newest) and move the cursor."""
        if index < 0 or index >= len(self._entries):
            return None
        self._cursor = index
        return self._entries[index]

    def select_previous(self) -> HistoryEntry | None:
        """Move the history cursor one entry older (staying at the oldest entry).

        With no cursor yet, matches `rewind(1) or latest()` semantics.
        """
        if not self._entries:
            return None
        if self._cursor is None:
            self._cursor = max(0, len(self._entries) - 2)
        elif self._cursor > 0:
            self._cursor -= 1
        return self._entries[self._cursor]

    def rewind(self, steps: int = 1) -> HistoryEntry | None:
        """Return the photo `steps` back from the newest (1 = previous photo)."""
        if steps < 1:
            raise ValueError(f"steps must be >= 1, got {steps}")
        if steps >= len(self._entries):
            return None
        return self._entries[-1 - steps]

    def remove(self, photo_id: int) -> int:
        """Drop all history entries for `photo_id`; return the number removed."""
        old_entries = list(self._entries)
        old_cursor = self._cursor
        current_entry = (
            old_entries[old_cursor]
            if old_cursor is not None and 0 <= old_cursor < len(old_entries)
            else None
        )
        new_entries = [entry for entry in old_entries if entry.photo_id != photo_id]
        removed = len(old_entries) - len(new_entries)
        if removed == 0:
            return 0
        if current_entry is None or current_entry.photo_id == photo_id:
            self._cursor = None
        else:
            removed_before = sum(
                1 for entry in old_entries[:old_cursor] if entry.photo_id == photo_id
            )
            new_cursor = old_cursor - removed_before
            self._cursor = min(new_cursor, len(new_entries) - 1) if new_entries else None
        self._entries = deque(new_entries, maxlen=self._entries.maxlen)
        return removed

    def clear(self) -> None:
        """Release all stored images."""
        self._entries.clear()
        self._cursor = None
