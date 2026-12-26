"""Display backends: colour-type-aware Waveshare adapter and simulated display."""

from __future__ import annotations

import importlib
import inspect
import logging
from typing import Any, Protocol

from PIL import Image

from .config import COLOR_MODES, DisplayConfig

log = logging.getLogger("ukukhumbula.display")

_BWR_PALETTE = [0, 0, 0, 255, 255, 255, 255, 0, 0] + [0, 0, 0] * 253


class DisplayError(RuntimeError):
    """Raised when the display cannot be opened, validated or driven."""


class Display(Protocol):
    """Display lifecycle used by the banner and slideshow flows."""

    def open(self) -> None: ...

    def clear(self) -> None: ...

    def show(self, image: Image.Image) -> None: ...

    def sleep(self) -> None: ...

    def close(self, *, clear: bool = True) -> None: ...


def _mono_image(image: Image.Image) -> Image.Image:
    """1-bit black/white with Floyd-Steinberg dithering."""
    return image.convert("L").convert("1", dither=Image.Dither.FLOYDSTEINBERG)


def _quantize_bwr(image: Image.Image) -> Image.Image:
    """Quantize an RGB image to the black/white/red palette (palette-indexed image)."""
    palette = Image.new("P", (1, 1))
    palette.putpalette(_BWR_PALETTE)
    return image.convert("RGB").quantize(palette=palette, dither=Image.Dither.FLOYDSTEINBERG)


def _bwr_planes(image: Image.Image) -> tuple[Image.Image, Image.Image]:
    """Split an RGB image into (black-plane, red-plane) 1-bit masks for BWR panels.

    In Waveshare's two-buffer BWR drivers, a 0 bit on a plane applies that plane's ink
    (black or red) and 1 leaves the paper white.
    """
    quantized = _quantize_bwr(image)
    indexes = quantized.tobytes()
    size = image.size
    black = Image.frombytes(
        "L", size, bytes(0 if index == 0 else 255 for index in indexes)
    ).convert("1")
    red = Image.frombytes("L", size, bytes(0 if index == 2 else 255 for index in indexes)).convert(
        "1"
    )
    return black, red


def _takes_two_buffers(method: Any) -> bool:
    """True when a driver's display() takes two image buffers (e.g. black + red)."""
    try:
        params = list(inspect.signature(method).parameters.values())
    except (TypeError, ValueError):
        return False
    positional = [
        param
        for param in params
        if param.kind in (param.POSITIONAL_ONLY, param.POSITIONAL_OR_KEYWORD)
        and param.default is param.empty
    ]
    return len(positional) >= 2


def _gray4_init(epd: Any) -> Any:
    return getattr(epd, "init_4Gray", None) or getattr(epd, "Init_4Gray", None)


def _supports_gray4(epd: Any) -> bool:
    return (
        all(hasattr(epd, name) for name in ("getbuffer_4Gray", "display_4Gray"))
        and _gray4_init(epd) is not None
    )


def _gray4_image(image: Image.Image, epd: Any) -> Image.Image:
    """Quantize an image to the panel's 4 grey levels (GRAY4 black .. GRAY1 white)."""
    levels = [
        getattr(epd, "GRAY4", 0x00),
        getattr(epd, "GRAY3", 0x80),
        getattr(epd, "GRAY2", 0xC0),
        getattr(epd, "GRAY1", 0xFF),
    ]
    lut = [levels[min(3, (value * 3 + 127) // 255)] for value in range(256)]
    return image.convert("L").point(lut)


class SimulatedDisplay:
    """No-hardware stand-in: logs the display lifecycle instead of touching SPI/GPIO."""

    def __init__(self, config: DisplayConfig) -> None:
        self.config = config
        self.is_open = False

    def open(self) -> None:
        self.is_open = True
        log.info(
            "simulated display: opened %s (%dx%d, color_mode=%s)",
            self.config.driver,
            self.config.width,
            self.config.height,
            self.config.color_mode,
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

    def sleep(self) -> None:
        self._require_open()
        self.is_open = False
        log.info("simulated display: entered deep sleep (image preserved)")

    def close(self, *, clear: bool = True) -> None:
        if not self.is_open:
            return
        self.is_open = False
        if clear:
            log.info("simulated display: cleared screen and entered deep sleep")
        else:
            log.info("simulated display: entered deep sleep (image preserved, no clear)")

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

    Handles different panel colour types:
    - auto: a two-buffer display() (black + red/yellow) is treated as B/W/Red; all
      single-buffer drivers receive RGB and apply their own conversion/palette
      (1-bit B/W, black/white/red, 7-colour ACeP, 6-colour, ...).
    - mono: 1-bit black/white dithered before calling the driver.
    - bwr: quantize to black/white/red; two-plane drivers are split automatically.
    - color: pass RGB to the driver (driver's palette applies).
    - gray4: 4-level greyscale for drivers with getbuffer_4Gray/display_4Gray.

    The vendor driver is imported lazily inside `open()` so tests and laptop runs
    never need hardware libraries. `close()` resets/cleans the screen by clearing it
    and putting the panel into deep sleep; it is safe to call repeatedly.
    """

    def __init__(self, config: DisplayConfig) -> None:
        self.config = config
        self._epd: Any = None
        self._open = False
        self._two_plane = False
        self._gray4 = False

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

    def _initializer(self) -> Any:
        if self.config.color_mode == "gray4":
            initializer = _gray4_init(self._epd)
            if initializer is None:
                raise DisplayError(
                    f"{self.config.module} does not support 4-gray mode (color_mode=gray4); "
                    "use color_mode=auto/mono or another display"
                )
            return initializer
        return self._epd.init

    def open(self) -> None:
        if self._open:
            return
        if self.config.color_mode not in COLOR_MODES:
            raise DisplayError(
                f"invalid color_mode {self.config.color_mode!r}; expected one of {COLOR_MODES}"
            )
        epd = self._epd if self._epd is not None else self._load_driver()
        self._epd = epd
        self._two_plane = _takes_two_buffers(epd.display)
        self._gray4 = _supports_gray4(epd)
        try:
            result = self._initializer()()
        except Exception as exc:
            self._safe_sleep()
            if isinstance(exc, DisplayError):
                raise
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
        rgb = image if image.mode == "RGB" else image.convert("RGB")
        mode = self.config.color_mode
        if mode == "gray4":
            if not self._gray4:
                raise DisplayError(
                    f"{self.config.module} does not support 4-gray mode (color_mode=gray4)"
                )
            buffer = self._epd.getbuffer_4Gray(_gray4_image(rgb, self._epd))
            self._epd.display_4Gray(buffer)
            return
        effective = "bwr" if (mode == "auto" and self._two_plane) else mode
        if effective == "mono":
            mono = _mono_image(rgb)
            if self._two_plane:
                white = Image.new("1", rgb.size, 255)
                self._epd.display(self._epd.getbuffer(mono), self._epd.getbuffer(white))
            else:
                self._epd.display(self._epd.getbuffer(mono))
        elif effective == "bwr":
            if self._two_plane:
                black, red = _bwr_planes(rgb)
                self._epd.display(self._epd.getbuffer(black), self._epd.getbuffer(red))
            else:
                bwr_rgb = _quantize_bwr(rgb).convert("RGB")
                self._epd.display(self._epd.getbuffer(bwr_rgb))
        else:  # "color", or "auto" on a single-buffer driver: driver applies its palette
            self._epd.display(self._epd.getbuffer(rgb))

    def sleep(self) -> None:
        """Put the panel into deep sleep while keeping the current image visible."""
        self._require_open()
        self._open = False
        self._safe_sleep()

    def close(self, *, clear: bool = True) -> None:
        """Finish with the panel: optionally clear to white, then put it to deep sleep.

        `clear=False` is the fast path used on interrupts during development: skip the
        slow full-screen clear refresh and only send the panel to deep sleep (no-op if
        it is already asleep, e.g. after a slideshow photo), leaving the image visible.

        TODO(dev-fast-interrupt): this no-clear path is a TEMPORARY DEVELOPMENT
        SHORTCUT so Ctrl-C is fast. Once development is complete, restore the correct
        behaviour (always clear before deep sleep on interruption) or make the fast
        path an explicit dev-only option; keep `clear=False` only if needed for an
        intentional dev flag.
        """
        if not self._open:
            return
        self._open = False
        if clear:
            try:
                self._epd.Clear()
            except Exception as exc:
                log.warning("failed to clear display during cleanup: %s", exc)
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
