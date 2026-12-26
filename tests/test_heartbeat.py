"""Tests for the PWM heartbeat status LED."""

from __future__ import annotations

import logging
import sys
import time
import types

import pytest

from ukukhumbula.heartbeat import HeartbeatLed


class _FakePWM:
    instances: list[_FakePWM] = []
    fail_init = False

    def __init__(self, pin: int) -> None:
        if _FakePWM.fail_init:
            raise RuntimeError("pin busy")
        self.pin = pin
        self.values: list[float] = []
        self.off_called = False
        self.closed = False
        _FakePWM.instances.append(self)

    @property
    def value(self) -> float:
        return self.values[-1] if self.values else 0.0

    @value.setter
    def value(self, new_value: float) -> None:
        self.values.append(float(new_value))

    def off(self) -> None:
        self.off_called = True

    def close(self) -> None:
        self.closed = True


@pytest.fixture(autouse=True)
def _reset_fake() -> None:
    _FakePWM.instances.clear()
    _FakePWM.fail_init = False


def _install_fake_gpiozero(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "gpiozero", types.SimpleNamespace(PWMLED=_FakePWM))


def test_heartbeat_pulses_pwm_on_configured_pin_and_stops(monkeypatch) -> None:
    _install_fake_gpiozero(monkeypatch)
    heartbeat = HeartbeatLed(23, period_seconds=0.04, steps=6, min_value=0.0, max_value=1.0)
    heartbeat.start()
    deadline = time.monotonic() + 2
    while time.monotonic() < deadline:
        if len(_FakePWM.instances) == 1 and len(_FakePWM.instances[0].values) >= 6:
            break
        time.sleep(0.01)
    assert heartbeat.running
    heartbeat.stop()
    assert not heartbeat.running

    device = _FakePWM.instances[0]
    assert device.pin == 23
    assert len(device.values) >= 6
    assert min(device.values) == 0.0
    assert max(device.values) == 1.0
    assert any(0.0 < value < 1.0 for value in device.values)
    assert device.off_called and device.closed
    assert all(0.0 <= value <= 1.0 for value in device.values)


def test_heartbeat_disabled_does_nothing(monkeypatch) -> None:
    monkeypatch.setitem(sys.modules, "gpiozero", None)
    heartbeat = HeartbeatLed(22, enabled=False)
    heartbeat.start()
    assert heartbeat.running is False
    heartbeat.stop()


def test_heartbeat_missing_gpiozero_logs_warning(
    monkeypatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setitem(sys.modules, "gpiozero", None)
    heartbeat = HeartbeatLed(22)
    with caplog.at_level(logging.WARNING, logger="ukukhumbula.heartbeat"):
        heartbeat.start()
    assert "gpiozero unavailable" in caplog.text
    assert heartbeat.running is False


def test_heartbeat_device_error_skips_led(monkeypatch, caplog) -> None:
    _install_fake_gpiozero(monkeypatch)
    _FakePWM.fail_init = True
    heartbeat = HeartbeatLed(22)
    with caplog.at_level(logging.WARNING, logger="ukukhumbula.heartbeat"):
        heartbeat.start()
    assert "cannot use GPIO pin 22" in caplog.text
    assert heartbeat.running is False


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"pin": -1}, "GPIO pin"),
        ({"pin": 18}, "reserved for the Waveshare display"),
        ({"pin": 22, "period_seconds": 0}, "period_seconds"),
        ({"pin": 22, "steps": 1}, "steps"),
        ({"pin": 22, "min_value": 0.8, "max_value": 0.2}, "PWM values"),
    ],
)
def test_heartbeat_validation(kwargs: dict[str, float], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        HeartbeatLed(**kwargs)  # type: ignore[arg-type]
