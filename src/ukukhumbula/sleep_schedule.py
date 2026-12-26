"""Sleep schedule: skip slideshow refreshes during a configured local-time window."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from datetime import datetime, time, timedelta

log = logging.getLogger("ukukhumbula.sleep")

DEFAULT_SLEEP_ENABLED = True
DEFAULT_SLEEP_START = "01:00"
DEFAULT_SLEEP_END = "07:00"
_TIME_RE = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d$")
_DEFAULT_START_TIME = time(1, 0)
_DEFAULT_END_TIME = time(7, 0)


def is_valid_time_string(value: str) -> bool:
    """True for a valid 24-hour HH:MM string."""
    return bool(_TIME_RE.fullmatch(value.strip()))


@dataclass(frozen=True)
class SleepSchedule:
    """Daily sleep window (local time); supports windows crossing midnight.

    A window is active from `start` (inclusive) until `end` (exclusive). `enabled=False`
    or `start == end` means no sleep window.
    """

    enabled: bool = DEFAULT_SLEEP_ENABLED
    start: time = _DEFAULT_START_TIME
    end: time = _DEFAULT_END_TIME

    @classmethod
    def from_settings(
        cls,
        enabled: bool,
        start_raw: str | None,
        end_raw: str | None,
    ) -> SleepSchedule:
        """Build a schedule from raw DB setting strings, falling back on invalid values."""
        return cls(
            enabled=enabled,
            start=cls._parse_time(start_raw, _DEFAULT_START_TIME, "sleep_start"),
            end=cls._parse_time(end_raw, _DEFAULT_END_TIME, "sleep_end"),
        )

    @staticmethod
    def _parse_time(raw: str | None, default: time, key: str) -> time:
        if raw is None:
            return default
        value = raw.strip()
        if not _TIME_RE.match(value):
            log.warning(
                "invalid settings.%s value %r; expected HH:MM (24h), using %s",
                key,
                raw,
                default.strftime("%H:%M"),
            )
            return default
        hour, minute = (int(part) for part in value.split(":"))
        return time(hour, minute)

    @property
    def label(self) -> str:
        return f"{self.start.strftime('%H:%M')}-{self.end.strftime('%H:%M')}"

    def is_active(self, now: datetime) -> bool:
        """True when local time `now` falls inside the sleep window."""
        if not self.enabled or self.start == self.end:
            return False
        current_seconds = now.hour * 3600 + now.minute * 60 + now.second
        start_seconds = self.start.hour * 3600 + self.start.minute * 60
        end_seconds = self.end.hour * 3600 + self.end.minute * 60
        if start_seconds < end_seconds:
            return start_seconds <= current_seconds < end_seconds
        return current_seconds >= start_seconds or current_seconds < end_seconds

    def next_end(self, now: datetime) -> datetime:
        """Next datetime at the configured `end` time (today or tomorrow)."""
        end_dt = now.replace(hour=self.end.hour, minute=self.end.minute, second=0, microsecond=0)
        if end_dt <= now:
            end_dt += timedelta(days=1)
        return end_dt

    def seconds_until_end(self, now: datetime) -> float:
        """Seconds from `now` until the current sleep window ends (0 if not active)."""
        if not self.is_active(now):
            return 0.0
        return max(0.0, (self.next_end(now) - now).total_seconds())
