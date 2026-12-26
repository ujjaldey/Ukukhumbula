"""Tests for the daily sleep schedule."""

from __future__ import annotations

from datetime import datetime, time

import pytest

from ukukhumbula.sleep_schedule import (
    DEFAULT_SLEEP_END,
    DEFAULT_SLEEP_START,
    SleepSchedule,
)


def test_defaults_are_seeded_window() -> None:
    schedule = SleepSchedule()
    assert schedule.enabled is True
    assert schedule.start == time(1, 0)
    assert schedule.end == time(7, 0)
    assert schedule.label == "01:00-07:00"
    assert DEFAULT_SLEEP_START == "01:00"
    assert DEFAULT_SLEEP_END == "07:00"


@pytest.mark.parametrize(
    ("hour", "minute", "expected"),
    [
        (0, 59, False),
        (1, 0, True),
        (3, 30, True),
        (6, 59, True),
        (7, 0, False),
        (12, 0, False),
    ],
)
def test_is_active_same_day_window(hour: int, minute: int, expected: bool) -> None:
    schedule = SleepSchedule(enabled=True, start=time(1, 0), end=time(7, 0))
    assert schedule.is_active(datetime(2026, 1, 1, hour, minute)) is expected


@pytest.mark.parametrize(
    ("hour", "expected"),
    [(22, False), (23, True), (0, True), (6, True), (7, False), (12, False)],
)
def test_is_active_overnight_window(hour: int, expected: bool) -> None:
    schedule = SleepSchedule(enabled=True, start=time(23, 0), end=time(7, 0))
    assert schedule.is_active(datetime(2026, 1, 1, hour, 0)) is expected


def test_disabled_or_zero_length_window_never_active() -> None:
    moment = datetime(2026, 1, 1, 3, 0)
    assert not SleepSchedule(enabled=False).is_active(moment)
    assert not SleepSchedule(enabled=True, start=time(1, 0), end=time(1, 0)).is_active(moment)


def test_seconds_until_end_for_same_day_and_overnight() -> None:
    same_day = SleepSchedule(enabled=True, start=time(1, 0), end=time(7, 0))
    assert same_day.seconds_until_end(datetime(2026, 1, 1, 5, 0)) == 2 * 3600.0
    assert same_day.seconds_until_end(datetime(2026, 1, 1, 12, 0)) == 0.0

    overnight = SleepSchedule(enabled=True, start=time(23, 0), end=time(7, 0))
    assert overnight.seconds_until_end(datetime(2026, 1, 1, 23, 30)) == 7.5 * 3600.0
    assert overnight.seconds_until_end(datetime(2026, 1, 2, 6, 0)) == 3600.0
    assert same_day.next_end(datetime(2026, 1, 1, 12, 0)) == datetime(2026, 1, 2, 7, 0)
    assert same_day.next_end(datetime(2026, 1, 1, 5, 0)) == datetime(2026, 1, 1, 7, 0)


def test_from_settings_parses_and_falls_back(caplog: pytest.LogCaptureFixture) -> None:
    parsed = SleepSchedule.from_settings(True, "22:15", "06:45")
    assert parsed.enabled is True
    assert parsed.start == time(22, 15)
    assert parsed.end == time(6, 45)

    fallback = SleepSchedule.from_settings(True, "25:00", "7:00")
    assert fallback.start == time(1, 0)
    assert fallback.end == time(7, 0)
    assert "invalid settings.sleep_start" in caplog.text
    assert "invalid settings.sleep_end" in caplog.text
