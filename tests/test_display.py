"""Tests for display backends: colour modes, Waveshare adapter and simulation."""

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
    two_plane: bool = False,
    gray4: bool = False,
) -> tuple[list[Any], list[Image.Image]]:
    calls: list[Any] = []
    buffers: list[Image.Image] = []

    class FakeEPD:
        GRAY1 = 0xFF
        GRAY2 = 0xC0
        GRAY3 = 0x80
        GRAY4 = 0x00

        def init(self) -> Any:
            calls.append("init")
            return init_result

        def Clear(self) -> None:
            calls.append("Clear")

        def getbuffer(self, image: Image.Image) -> tuple[str, str, tuple[int, int]]:
            calls.append(("getbuffer", image.mode, image.size))
            buffers.append(image.copy())
            return ("buffer", image.mode, image.size)

        def sleep(self) -> None:
            calls.append("sleep")

        if two_plane:

            def display(self, image: object, image_red: object) -> None:
                calls.append(("display2", image, image_red))

        else:

            def display(self, image: object) -> None:
                calls.append(("display", image))

        if gray4:

            def init_4Gray(self) -> int:
                calls.append("init_4Gray")
                return 0

            def getbuffer_4Gray(self, image: Image.Image) -> tuple[str, str, tuple[int, int]]:
                calls.append(("getbuffer_4Gray", image.mode, image.size))
                buffers.append(image.copy())
                return ("gray4_buffer", image.mode, image.size)

            def display_4Gray(self, image: object) -> None:
                calls.append(("display_4Gray", image))

    package = types.ModuleType("waveshare_epd")
    package.__path__ = []  # type: ignore[attr-defined]
    module = types.ModuleType(f"waveshare_epd.{name}")
    module.EPD_WIDTH = width  # type: ignore[attr-defined]
    module.EPD_HEIGHT = height  # type: ignore[attr-defined]
    module.EPD = FakeEPD  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "waveshare_epd", package)
    monkeypatch.setitem(sys.modules, f"waveshare_epd.{name}", module)
    return calls, buffers


def test_waveshare_display_lifecycle_opens_shows_sleeps_and_cleans_up(monkeypatch) -> None:
    calls, buffers = _install_fake_driver(monkeypatch)
    display = WaveshareDisplay(DisplayConfig(driver="fake_panel", width=600, height=448))

    display.open()
    display.open()  # idempotent while open
    display.clear()
    display.show(Image.new("RGB", (600, 448), "white"))
    display.sleep()  # deep sleep while keeping the image visible
    display.close()  # already asleep -> no extra hardware calls
    display.open()  # wake again
    display.close()  # reset & clean up: Clear + sleep
    display.close()  # idempotent

    assert calls == [
        "init",
        "Clear",
        ("getbuffer", "RGB", (600, 448)),
        ("display", ("buffer", "RGB", (600, 448))),
        "sleep",
        "init",
        "Clear",
        "sleep",
    ]
    assert len(buffers) == 1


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
    calls, _ = _install_fake_driver(monkeypatch, init_result=-1)
    display = WaveshareDisplay(DisplayConfig(driver="fake_panel", width=600, height=448))
    with pytest.raises(DisplayError, match="failed to initialize"):
        display.open()
    assert calls == ["init", "sleep"]
    display.close()
    assert calls == ["init", "sleep"]


def test_mono_color_mode_dithers_to_1bit(monkeypatch) -> None:
    calls, buffers = _install_fake_driver(monkeypatch, width=64, height=32)
    display = WaveshareDisplay(
        DisplayConfig(driver="fake_panel", width=64, height=32, color_mode="mono")
    )
    display.open()
    display.show(Image.new("RGB", (64, 32), "white"))
    assert buffers[0].mode == "1"
    assert calls[1] == ("getbuffer", "1", (64, 32))
    display.close()


def test_bwr_color_mode_single_plane_palette(monkeypatch) -> None:
    _, buffers = _install_fake_driver(monkeypatch, width=12, height=4)
    display = WaveshareDisplay(
        DisplayConfig(driver="fake_panel", width=12, height=4, color_mode="bwr")
    )
    image = Image.new("RGB", (12, 4), "white")
    for x in range(4):
        for y in range(4):
            image.putpixel((x, y), (0, 0, 0))
            image.putpixel((x + 4, y), (255, 0, 0))
    display.open()
    display.show(image)
    colors = {color for _, color in buffers[0].getcolors(maxcolors=1 << 16)}
    assert colors <= {(0, 0, 0), (255, 255, 255), (255, 0, 0)}
    display.close()


def test_auto_two_plane_driver_splits_bwr_into_black_and_red_buffers(monkeypatch) -> None:
    calls, buffers = _install_fake_driver(monkeypatch, two_plane=True, width=8, height=4)
    display = WaveshareDisplay(DisplayConfig(driver="fake_panel", width=8, height=4))
    image = Image.new("RGB", (8, 4), "white")
    for y in range(4):
        image.putpixel((0, y), (0, 0, 0))  # black region
        image.putpixel((2, y), (255, 0, 0))  # red region
    display.open()
    display.show(image)
    display.close()

    assert len(buffers) == 2
    black_plane, red_plane = buffers
    assert black_plane.mode == "1" and red_plane.mode == "1"
    assert black_plane.getpixel((0, 0)) == 0 and red_plane.getpixel((0, 0)) == 255
    assert black_plane.getpixel((2, 0)) == 255 and red_plane.getpixel((2, 0)) == 0
    assert black_plane.getpixel((5, 0)) == 255 and red_plane.getpixel((5, 0)) == 255
    assert any(call[0] == "display2" for call in calls if isinstance(call, tuple))


def test_mono_mode_on_two_plane_driver_uses_blank_red_plane(monkeypatch) -> None:
    _, buffers = _install_fake_driver(monkeypatch, two_plane=True, width=8, height=4)
    display = WaveshareDisplay(
        DisplayConfig(driver="fake_panel", width=8, height=4, color_mode="mono")
    )
    display.open()
    display.show(Image.new("RGB", (8, 4), "black"))
    assert len(buffers) == 2
    assert buffers[0].mode == "1" and buffers[1].mode == "1"
    assert buffers[1].getpixel((0, 0)) == 255
    display.close()


def test_gray4_mode_uses_driver_gray4_methods(monkeypatch) -> None:
    calls, buffers = _install_fake_driver(monkeypatch, gray4=True, width=8, height=4)
    display = WaveshareDisplay(
        DisplayConfig(driver="fake_panel", width=8, height=4, color_mode="gray4")
    )
    display.open()
    display.show(Image.new("RGB", (8, 4), "gray"))
    display.close()

    assert "init_4Gray" in calls and "init" not in calls
    assert ("getbuffer_4Gray", "L", (8, 4)) in calls
    assert any(call[0] == "display_4Gray" for call in calls if isinstance(call, tuple))
    assert buffers[0].mode == "L"
    assert set(buffers[0].tobytes()) <= {0x00, 0x80, 0xC0, 0xFF}


def test_gray4_mode_unsupported_driver_raises(monkeypatch) -> None:
    _install_fake_driver(monkeypatch, width=8, height=4)
    display = WaveshareDisplay(
        DisplayConfig(driver="fake_panel", width=8, height=4, color_mode="gray4")
    )
    with pytest.raises(DisplayError, match="does not support 4-gray"):
        display.open()


def test_invalid_color_mode_raises(monkeypatch) -> None:
    _install_fake_driver(monkeypatch, width=8, height=4)
    display = WaveshareDisplay(
        DisplayConfig(driver="fake_panel", width=8, height=4, color_mode="cmyk")
    )
    with pytest.raises(DisplayError, match="invalid color_mode"):
        display.open()


def test_simulated_display_lifecycle(caplog: pytest.LogCaptureFixture) -> None:
    config = DisplayConfig(driver="epd5in65f", width=600, height=448)
    display = create_display(config, simulate=True)
    assert isinstance(display, SimulatedDisplay)

    with caplog.at_level(logging.INFO, logger="ukukhumbula.display"):
        display.open()
        display.clear()
        display.show(Image.new("RGB", (600, 448), "white"))
        display.sleep()
        display.close()
        display.open()
        display.close()

    assert "simulated display: opened epd5in65f (600x448, color_mode=auto)" in caplog.text
    assert "simulated display: cleared screen" in caplog.text
    assert "simulated display: showed image (600x448, RGB)" in caplog.text
    assert "simulated display: entered deep sleep (image preserved)" in caplog.text
    assert "simulated display: cleared screen and entered deep sleep" in caplog.text


def test_waveshare_display_fast_close_sleeps_without_clear(monkeypatch) -> None:
    calls, _ = _install_fake_driver(monkeypatch)
    display = WaveshareDisplay(DisplayConfig(driver="fake_panel", width=600, height=448))
    display.open()
    display.close(clear=False)
    display.close(clear=False)  # already asleep -> no-op, no clear, fast
    assert calls == ["init", "sleep"]


def test_simulated_display_fast_close_logs_sleep_without_clear(
    caplog: pytest.LogCaptureFixture,
) -> None:
    display = create_display(DisplayConfig(), simulate=True)
    with caplog.at_level(logging.INFO, logger="ukukhumbula.display"):
        display.open()
        display.close(clear=False)
        display.close(clear=False)  # already closed -> no duplicate log
    assert "simulated display: entered deep sleep (image preserved, no clear)" in caplog.text
    assert "cleared screen and entered deep sleep" not in caplog.text
    assert caplog.text.count("entered deep sleep (image preserved, no clear)") == 1


def test_simulated_display_requires_open_and_right_size() -> None:
    config = DisplayConfig(driver="epd5in65f", width=600, height=448)
    display = create_display(config, simulate=True)
    with pytest.raises(DisplayError, match="not open"):
        display.clear()
    display.open()
    with pytest.raises(DisplayError, match="does not match panel"):
        display.show(Image.new("RGB", (10, 10), "white"))
    display.sleep()
    with pytest.raises(DisplayError, match="not open"):
        display.show(Image.new("RGB", (600, 448), "white"))


def test_create_display_defaults_to_waveshare_adapter() -> None:
    assert isinstance(create_display(DisplayConfig()), WaveshareDisplay)
