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
        self.resize(max_length)

    @property
    def max_length(self) -> int:
        return int(self._entries.maxlen or 0)

    def resize(self, max_length: int) -> None:
        """Set capacity (>= 0); shrinking evicts the oldest entries immediately."""
        if max_length < 0:
            raise ValueError(f"history max_length must be >= 0, got {max_length}")
        entries = list(self._entries)[-max_length:] if max_length > 0 else []
        self._entries = deque(entries, maxlen=max_length)

    def add(self, entry: HistoryEntry) -> None:
        """Append a newly loaded photo (FIFO evicts the oldest when full)."""
        if self.max_length == 0:
            return
        self._entries.append(entry)

    def __len__(self) -> int:
        return len(self._entries)

    def entries(self) -> tuple[HistoryEntry, ...]:
        """All entries oldest -> newest."""
        return tuple(self._entries)

    def latest(self) -> HistoryEntry | None:
        return self._entries[-1] if self._entries else None

    def rewind(self, steps: int = 1) -> HistoryEntry | None:
        """Return the photo `steps` back from the newest (1 = previous photo)."""
        if steps < 1:
            raise ValueError(f"steps must be >= 1, got {steps}")
        if steps >= len(self._entries):
            return None
        return self._entries[-1 - steps]

    def clear(self) -> None:
        """Release all stored images."""
        self._entries.clear()
