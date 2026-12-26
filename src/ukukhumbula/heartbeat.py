"""Calm PWM heartbeat status LED (GPIO via gpiozero, lazily imported)."""

from __future__ import annotations

import logging
import math
import threading
from typing import Any

from .config import DISPLAY_RESERVED_GPIO_PINS

log = logging.getLogger("ukukhumbula.heartbeat")


class HeartbeatLed:
    """Drive a PWM LED on a GPIO pin with a slow smooth breathing pattern."""

    def __init__(
        self,
        pin: int,
        *,
        enabled: bool = True,
        period_seconds: float = 2.4,
        steps: int = 48,
        min_value: float = 0.04,
        max_value: float = 0.65,
    ) -> None:
        if pin < 0:
            raise ValueError(f"GPIO pin must be >= 0, got {pin}")
        if pin in DISPLAY_RESERVED_GPIO_PINS:
            raise ValueError(
                f"GPIO pin {pin} is reserved for the Waveshare display "
                f"({sorted(DISPLAY_RESERVED_GPIO_PINS)}); choose a free pin"
            )
        if period_seconds <= 0 or steps < 2:
            raise ValueError("period_seconds must be > 0 and steps >= 2")
        if not 0.0 <= min_value <= max_value <= 1.0:
            raise ValueError("PWM values must satisfy 0 <= min <= max <= 1")
        self.pin = pin
        self.enabled = enabled
        self.period_seconds = period_seconds
        self.steps = steps
        self.min_value = min_value
        self.max_value = max_value
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._device: Any = None

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        if not self.enabled:
            log.info("heartbeat: LED disabled in config.ini")
            return
        if self._thread is not None:
            return
        try:
            from gpiozero import PWMLED
        except Exception as exc:
            log.warning("heartbeat: gpiozero unavailable; LED skipped (%s)", exc)
            return
        try:
            self._device = PWMLED(self.pin)
            self._device.value = 0.0
        except Exception as exc:
            log.warning("heartbeat: cannot use GPIO pin %d: %s", self.pin, exc)
            self._device = None
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._pulse_loop, name="heartbeat-led", daemon=True)
        self._thread.start()
        log.info("heartbeat: PWM LED on GPIO%d", self.pin)

    def _pulse_loop(self) -> None:
        step_seconds = self.period_seconds / self.steps
        index = 0
        while not self._stop.is_set():
            phase = 2.0 * math.pi * index / self.steps
            factor = (1.0 - math.cos(phase)) / 2.0
            value = self.min_value + (self.max_value - self.min_value) * factor
            try:
                self._device.value = value
            except Exception as exc:
                log.warning("heartbeat: LED update failed: %s", exc)
                break
            index = (index + 1) % self.steps
            if self._stop.wait(step_seconds):
                break

    def stop(self) -> None:
        self._stop.set()
        thread = self._thread
        self._thread = None
        if thread is not None and thread.is_alive():
            thread.join(timeout=2.0)
        device = self._device
        self._device = None
        if device is not None:
            try:
                device.off()
            except Exception as exc:
                log.warning("heartbeat: failed to turn LED off: %s", exc)
            try:
                device.close()
            except Exception as exc:
                log.warning("heartbeat: failed to close LED device: %s", exc)
