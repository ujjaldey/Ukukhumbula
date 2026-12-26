"""Tests for display backends: Waveshare adapter and simulated display."""

from __future__ import annotations

import logging
import sys
import types
from typing import Any

import pytest
from PIL import Image

from ukukhumbula.config import DisplayConfig
from ukukhumbula.display import (
    DisplayError,
    SimulatedDisplay,
    WaveshareDisplay,
    create_display,
)


def _install_fake_driver(
    monkeypatch: pytest.MonkeyPatch,
    *,
    name: str = "fake_panel",
    width: int = 600,
    height: int = 448,
    init_result: Any = 0,
) -> list[str]:
    calls: list[str] = []

    class FakeEPD:
        def init(self) -> Any:
            calls.append("init")
            return init_result

        def Clear(self) -> None:
            calls.append("Clear")

        def getbuffer(self, image: Image.Image) -> tuple[str, tuple[int, int]]:
            calls.append("getbuffer")
            return ("buffer", image.size)

        def display(self, buffer: object) -> None:
            calls.append(f"display:{buffer}")

        def sleep(self) -> None:
            calls.append("sleep")

    package = types.ModuleType("waveshare_epd")
    package.__path__ = []  # type: ignore[attr-defined]
    module = types.ModuleType(f"waveshare_epd.{name}")
    module.EPD_WIDTH = width  # type: ignore[attr-defined]
    module.EPD_HEIGHT = height  # type: ignore[attr-defined]
    module.EPD = FakeEPD  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "waveshare_epd", package)
    monkeypatch.setitem(sys.modules, f"waveshare_epd.{name}", module)
    return calls


def test_waveshare_display_lifecycle_opens_shows_and_cleans_up(monkeypatch) -> None:
    calls = _install_fake_driver(monkeypatch)
    config = DisplayConfig(driver="fake_panel", width=600, height=448)
    display = WaveshareDisplay(config)

    display.open()
    display.open()  # idempotent while open
    display.clear()
    display.show(Image.new("RGB", (600, 448), "white"))
    display.close()
    display.close()  # idempotent; no extra hardware calls

    assert calls == [
        "init",
        "Clear",
        "getbuffer",
        "display:('buffer', (600, 448))",
        "Clear",
        "sleep",
    ]


def test_waveshare_display_rejects_wrong_image_size(monkeypatch) -> None:
    _install_fake_driver(monkeypatch)
    display = WaveshareDisplay(DisplayConfig(driver="fake_panel", width=600, height=448))
    display.open()
    with pytest.raises(DisplayError, match="does not match panel"):
        display.show(Image.new("RGB", (10, 10), "white"))
    display.close()


def test_waveshare_display_requires_installed_driver() -> None:
    display = WaveshareDisplay(DisplayConfig(driver="definitely_missing_panel_xyz"))
    with pytest.raises(DisplayError, match="make install-deps"):
        display.open()


def test_waveshare_display_rejects_resolution_mismatch(monkeypatch) -> None:
    _install_fake_driver(monkeypatch, width=800, height=480)
    display = WaveshareDisplay(DisplayConfig(driver="fake_panel", width=600, height=448))
    with pytest.raises(DisplayError, match="config.ini says 600x448"):
        display.open()


def test_waveshare_display_init_failure_sleeps_and_raises(monkeypatch) -> None:
    calls = _install_fake_driver(monkeypatch, init_result=-1)
    display = WaveshareDisplay(DisplayConfig(driver="fake_panel", width=600, height=448))
    with pytest.raises(DisplayError, match="failed to initialize"):
        display.open()
    assert calls == ["init", "sleep"]
    display.close()  # not open -> no additional hardware calls
    assert calls == ["init", "sleep"]


def test_simulated_display_lifecycle(caplog: pytest.LogCaptureFixture) -> None:
    config = DisplayConfig(driver="epd5in65f", width=600, height=448)
    display = create_display(config, simulate=True)
    assert isinstance(display, SimulatedDisplay)

    with caplog.at_level(logging.INFO, logger="ukukhumbula.display"):
        display.open()
        display.clear()
        display.show(Image.new("RGB", (600, 448), "white"))
        display.close()
        display.close()

    assert "simulated display: opened epd5in65f (600x448)" in caplog.text
    assert "simulated display: cleared screen" in caplog.text
    assert "simulated display: showed image (600x448, RGB)" in caplog.text
    assert "simulated display: cleared screen and entered deep sleep" in caplog.text


def test_simulated_display_requires_open_and_right_size() -> None:
    config = DisplayConfig(driver="epd5in65f", width=600, height=448)
    display = create_display(config, simulate=True)
    with pytest.raises(DisplayError, match="not open"):
        display.clear()
    display.open()
    with pytest.raises(DisplayError, match="does not match panel"):
        display.show(Image.new("RGB", (10, 10), "white"))
    display.close()
    with pytest.raises(DisplayError, match="not open"):
        display.show(Image.new("RGB", (600, 448), "white"))


def test_create_display_defaults_to_waveshare_adapter() -> None:
    assert isinstance(create_display(DisplayConfig()), WaveshareDisplay)
