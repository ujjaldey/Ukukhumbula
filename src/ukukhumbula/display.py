"""E-paper display backends: Waveshare driver adapter and no-hardware simulation."""

from __future__ import annotations

import importlib
import logging
from typing import Any, Protocol

from PIL import Image

from .config import DisplayConfig

log = logging.getLogger("ukukhumbula.display")


class DisplayError(RuntimeError):
    """Raised when the display cannot be opened, validated or driven."""


class Display(Protocol):
    """Display lifecycle used by the banner flow."""

    def open(self) -> None: ...

    def clear(self) -> None: ...

    def show(self, image: Image.Image) -> None: ...

    def close(self) -> None: ...


class SimulatedDisplay:
    """No-hardware stand-in: logs the display lifecycle instead of touching SPI/GPIO."""

    def __init__(self, config: DisplayConfig) -> None:
        self.config = config
        self.is_open = False

    def open(self) -> None:
        self.is_open = True
        log.info(
            "simulated display: opened %s (%dx%d)",
            self.config.driver,
            self.config.width,
            self.config.height,
        )

    def clear(self) -> None:
        self._require_open()
        log.info("simulated display: cleared screen")

    def show(self, image: Image.Image) -> None:
        self._require_open()
        self._check_size(image)
        log.info(
            "simulated display: showed image (%dx%d, %s)", image.width, image.height, image.mode
        )

    def close(self) -> None:
        if not self.is_open:
            return
        self.is_open = False
        log.info("simulated display: cleared screen and entered deep sleep")

    def _require_open(self) -> None:
        if not self.is_open:
            raise DisplayError("display is not open")

    def _check_size(self, image: Image.Image) -> None:
        if image.size != (self.config.width, self.config.height):
            raise DisplayError(
                f"image size {image.size[0]}x{image.size[1]} does not match panel "
                f"{self.config.width}x{self.config.height}"
            )


class WaveshareDisplay:
    """Adapter around a Waveshare `waveshare_epd.<driver>.EPD` class.

    The vendor driver is imported lazily inside `open()` so tests and laptop runs
    never need hardware libraries. `close()` always resets/cleans the screen by
    clearing it and putting the panel into deep sleep; it is safe to call repeatedly.
    """

    def __init__(self, config: DisplayConfig) -> None:
        self.config = config
        self._epd: Any = None
        self._open = False

    def _load_driver(self) -> Any:
        try:
            module = importlib.import_module(self.config.module)
        except ImportError as exc:
            raise DisplayError(
                f"Waveshare driver module '{self.config.module}' is not installed ({exc}). "
                "On the Pi run 'make install-deps', or select another display in config.ini."
            ) from exc
        epd_class = getattr(module, "EPD", None)
        if epd_class is None:
            raise DisplayError(
                f"{self.config.module} has no EPD class; check [display] driver in config.ini"
            )
        module_width = getattr(module, "EPD_WIDTH", None)
        module_height = getattr(module, "EPD_HEIGHT", None)
        if (
            module_width is not None
            and module_height is not None
            and (int(module_width), int(module_height)) != (self.config.width, self.config.height)
        ):
            raise DisplayError(
                f"config.ini says {self.config.width}x{self.config.height} but "
                f"{self.config.module} is {module_width}x{module_height}; "
                "fix [display] width/height in config.ini"
            )
        return epd_class()

    def open(self) -> None:
        if self._open:
            return
        epd = self._epd if self._epd is not None else self._load_driver()
        self._epd = epd
        try:
            result = epd.init()
        except Exception as exc:
            self._safe_sleep()
            raise DisplayError(f"failed to initialize display {self.config.driver}: {exc}") from exc
        if result not in (None, 0):
            self._safe_sleep()
            raise DisplayError(
                f"failed to initialize display {self.config.driver} (init returned {result!r})"
            )
        self._open = True

    def clear(self) -> None:
        self._require_open()
        self._epd.Clear()

    def show(self, image: Image.Image) -> None:
        self._require_open()
        if image.size != (self.config.width, self.config.height):
            raise DisplayError(
                f"image size {image.size[0]}x{image.size[1]} does not match panel "
                f"{self.config.width}x{self.config.height}"
            )
        if image.mode != "RGB":
            image = image.convert("RGB")
        buffer = self._epd.getbuffer(image)
        self._epd.display(buffer)

    def close(self) -> None:
        """Reset and clean up the screen: clear to white, then put the panel to deep sleep."""
        if not self._open:
            return
        self._open = False
        try:
            self._epd.Clear()
        except Exception as exc:
            log.warning("failed to clear display during cleanup: %s", exc)
        finally:
            self._safe_sleep()

    def _require_open(self) -> None:
        if not self._open:
            raise DisplayError("display is not open")

    def _safe_sleep(self) -> None:
        if self._epd is None:
            return
        try:
            self._epd.sleep()
        except Exception as exc:
            log.warning("failed to put display to sleep: %s", exc)


def create_display(config: DisplayConfig, *, simulate: bool = False) -> Display:
    """Create the display backend for the given config."""
    if simulate:
        return SimulatedDisplay(config)
    return WaveshareDisplay(config)
