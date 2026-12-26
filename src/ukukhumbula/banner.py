"""Banner screen rendering and lifecycle (show for N seconds, always clean up)."""

from __future__ import annotations

import contextlib
import logging
import threading
from collections.abc import Sequence
from functools import lru_cache
from pathlib import Path
from typing import Any

import qrcode
from PIL import Image, ImageDraw, ImageFont

from .config import DisplayConfig
from .display import Display

log = logging.getLogger("ukukhumbula.banner")

# Single bundled OFL font family (assets/fonts) — the Pi has no system fonts installed.
# Wheels bundle the font at ukukhumbula/assets/fonts; source checkouts use ROOT/assets/fonts.
PROJECT_ROOT = Path(__file__).resolve().parents[2]
_PACKAGE_DIR = Path(__file__).resolve().parent
FONT_DIR = _PACKAGE_DIR / "assets" / "fonts"
if not FONT_DIR.is_dir():
    FONT_DIR = PROJECT_ROOT / "assets" / "fonts"
FONT_FILE = "Alkatra.ttf"  # Alkatra variable font: weight axis 400-700
BODY_WEIGHT = 500
BOLD_WEIGHT = 700
NORMAL_WEIGHT = 400  # regular Alkatra weight for plain message screens

BANNER_TITLE = "Memorias 3"
EMPTY_TITLE = "No photos found"
EMPTY_SUBTITLE = "Add photos to get started"
BANNER_LINES = (
    "Project Ukukhumbula",
    "Designed and Built by Ujjal Dey.",
)
# Attribution is drawn as styled segments of the same Alkatra font:
# "Ujjal Dey" is bold (weight 700), the rest is medium (weight 500).
SUBTITLE_FIRST = (("Project Ukukhumbula", BODY_WEIGHT),)
SUBTITLE_SECOND = (
    ("Designed and Built by ", BODY_WEIGHT),
    ("Ujjal Dey", BOLD_WEIGHT),
    (".", BODY_WEIGHT),
)
# Placeholder QR content — replace with the real link later.
QR_SAMPLE_DATA = "https://example.com/ukukhumbula"

# The 7 inks of the Waveshare 5.65" (F) panel, matching the driver palette (RGB).
BLACK = (0, 0, 0)
WHITE = (255, 255, 255)
GREEN = (0, 255, 0)
BLUE = (0, 0, 255)
RED = (255, 0, 0)
YELLOW = (255, 255, 0)
ORANGE = (255, 128, 0)
PALETTE = (BLACK, WHITE, GREEN, BLUE, RED, YELLOW, ORANGE)

SegmentSpec = Sequence[tuple[str, int]]


@lru_cache(maxsize=64)
def _load_font(size: int, weight: int) -> Any:
    """Load Alkatra at the requested weight, falling back to Pillow's default font."""
    path = FONT_DIR / FONT_FILE
    if path.is_file():
        try:
            font = ImageFont.truetype(str(path), size=max(1, size))
        except OSError:
            font = None
        if font is not None:
            if hasattr(font, "set_variation_by_axes"):
                with contextlib.suppress(OSError, ValueError):
                    font.set_variation_by_axes([weight])
            return font
    try:
        return ImageFont.load_default(size=max(1, size))
    except TypeError:  # Pillow < 10.1 has no size argument
        return ImageFont.load_default()


def _fit_font(text: str, max_width: int, start_size: int, weight: int) -> Any:
    """Return the largest Alkatra font <= start_size that fits `text` within max_width."""
    low, high = 6, max(6, start_size)
    best = _load_font(low, weight)
    while low <= high:
        size = (low + high) // 2
        font = _load_font(size, weight)
        left, top, right, bottom = font.getbbox(text)
        if right - left <= max_width:
            best = font
            low = size + 1
        else:
            high = size - 1
    return best


def _rich_fonts(spec: SegmentSpec, size: int) -> list[tuple[str, Any]]:
    return [(text, _load_font(size, weight)) for text, weight in spec]


def _fit_rich_size(spec: SegmentSpec, max_width: int, start_size: int) -> int:
    """Largest shared font size <= start_size that fits a mixed-style line."""
    low, high = 6, max(6, start_size)
    best = low
    while low <= high:
        size = (low + high) // 2
        width = sum(font.getlength(text) for text, font in _rich_fonts(spec, size))
        if width <= max_width:
            best = size
            low = size + 1
        else:
            high = size - 1
    return best


def _draw_centered(
    draw: ImageDraw.ImageDraw,
    center_x: int,
    center_y: int,
    text: str,
    font: Any,
    fill: tuple[int, int, int],
) -> None:
    left, top, right, bottom = draw.textbbox((0, 0), text, font=font)
    x = center_x - (right - left) // 2 - left
    y = center_y - (bottom - top) // 2 - top
    draw.text((x, y), text, font=font, fill=fill)


def _draw_rich_line(
    draw: ImageDraw.ImageDraw,
    center_x: int,
    center_y: int,
    spec: SegmentSpec,
    size: int,
    fill: tuple[int, int, int],
) -> None:
    """Draw a mixed-style line (e.g. italic/bold words) centred as one unit."""
    fonts = _rich_fonts(spec, size)
    total_width = sum(font.getlength(text) for text, font in fonts)
    x = center_x - total_width / 2
    top_min, bottom_max = 0, 0
    for text, font in fonts:
        _, top, _, bottom = font.getbbox(text, anchor="ls")
        top_min = min(top_min, top)
        bottom_max = max(bottom_max, bottom)
    baseline = center_y - (top_min + bottom_max) / 2
    for text, font in fonts:
        draw.text((x, baseline), text, font=font, fill=fill, anchor="ls")
        x += font.getlength(text)


def _draw_palette_band(
    draw: ImageDraw.ImageDraw,
    left: int,
    right: int,
    top: int,
    height: int,
    colors: Sequence[tuple[int, int, int]],
) -> None:
    """Draw a horizontal band split into equal colour segments."""
    segment = (right - left + 1) / len(colors)
    for index, color in enumerate(colors):
        x0 = left + round(index * segment)
        x1 = left + round((index + 1) * segment) - 1
        draw.rectangle((x0, top, x1, top + height - 1), fill=color)


def render_qr(data: str, max_size: int) -> Image.Image:
    """Render a crisp black/white QR code for `data` at most `max_size` pixels wide."""
    if max_size < 21:
        raise ValueError(f"max_size too small for a QR code: {max_size}")
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, border=2)
    qr.add_data(data)
    qr.make(fit=True)
    matrix = qr.get_matrix()
    modules = len(matrix)
    box = max(1, max_size // modules)
    side = modules * box
    image = Image.new("RGB", (side, side), WHITE)
    draw = ImageDraw.Draw(image)
    for row_index, row in enumerate(matrix):
        for col_index, filled in enumerate(row):
            if filled:
                x0 = col_index * box
                y0 = row_index * box
                draw.rectangle((x0, y0, x0 + box - 1, y0 + box - 1), fill=BLACK)
    return image


def render_banner(
    size: tuple[int, int],
    *,
    title: str = BANNER_TITLE,
    qr_data: str = QR_SAMPLE_DATA,
) -> Image.Image:
    """Render the centred single-column banner in the panel's palette colours.

    Order: header ("Memorias 3") -> QR code -> attribution lines at the bottom.
    """
    width, height = size
    if width <= 0 or height <= 0:
        raise ValueError(f"size must be positive, got {size}")

    image = Image.new("RGB", size, WHITE)
    draw = ImageDraw.Draw(image)
    stripe_height = max(4, height // 24)
    margin_x = max(8, width // 32)
    inner_width = width - 2 * margin_x
    center_x = width // 2

    # Seven-colour stripes top and bottom, echoing the 7-colour e-Paper panel.
    _draw_palette_band(draw, 0, width - 1, 0, stripe_height, PALETTE)
    _draw_palette_band(draw, 0, width - 1, height - stripe_height, stripe_height, PALETTE[::-1])

    # 1. Header: "Memorias 3" — the largest text, stylish Alkatra (bold weight),
    #    capped to ~82% of the panel width with comfortable padding below the stripe.
    title_width = min(inner_width, max(20, int(width * 0.82)))
    title_font = _fit_font(title, title_width, int(height * 0.40), BOLD_WEIGHT)
    _draw_centered(draw, center_x, int(height * 0.25), title, title_font, BLACK)

    # 2. QR code, centred and placed low on the panel (below the header).
    qr_max = min(int(width * 0.22), int(height * 0.30))
    if qr_max >= 29:
        qr_image = render_qr(qr_data, qr_max)
        qr_left = (width - qr_image.width) // 2
        qr_top = int(height * 0.50)
        image.paste(qr_image, (qr_left, qr_top))

    # 3. Attribution lines near the bottom: line 1 ("Project Ukukhumbula"), line 2
    #    ("Designed and Built by Ujjal Dey." with Ujjal Dey bold) at a smaller size.
    line1_size = _fit_rich_size(SUBTITLE_FIRST, inner_width, int(height * 0.043))
    line2_size = _fit_rich_size(SUBTITLE_SECOND, inner_width, max(8, int(line1_size * 0.74)))
    line2_y = height - stripe_height - max(10, int(height * 0.04))
    line1_y = line2_y - int((line1_size + line2_size) * 0.68)
    _draw_rich_line(draw, center_x, line1_y, SUBTITLE_FIRST, line1_size, BLACK)
    _draw_rich_line(draw, center_x, line2_y, SUBTITLE_SECOND, line2_size, BLACK)

    return image


def render_no_photos(size: tuple[int, int]) -> Image.Image:
    """Render a simple plain message screen: 'No photos found' / 'Add photos to get started'"""
    width, height = size
    if width <= 0 or height <= 0:
        raise ValueError(f"size must be positive, got {size}")
    image = Image.new("RGB", size, WHITE)
    draw = ImageDraw.Draw(image)
    margin_x = max(12, width // 20)
    max_width = min(width - 2 * margin_x, int(width * 0.72))
    center_x = width // 2
    font_size = int(height * 0.085)
    # Both lines share the same regular-weight size, fitted to the panel width.
    first = _fit_rich_size(((EMPTY_SUBTITLE, NORMAL_WEIGHT),), max_width, font_size)
    second = _fit_rich_size(((EMPTY_TITLE, NORMAL_WEIGHT),), max_width, font_size)
    font = _load_font(min(first, second), NORMAL_WEIGHT)
    _draw_centered(draw, center_x, int(height * 0.43), EMPTY_TITLE, font, BLACK)
    _draw_centered(draw, center_x, int(height * 0.56), EMPTY_SUBTITLE, font, BLACK)
    return image


def show_banner(
    display: Display,
    config: DisplayConfig,
    seconds: float,
    stop: threading.Event,
    *,
    qr_data: str = QR_SAMPLE_DATA,
) -> bool:
    """Open the display, show the banner for `seconds` seconds, then always clean up.

    The screen is cleared on start, the banner is displayed for the configured
    duration, and on completion, interruption (SIGINT/SIGTERM via `stop`) or error
    the display is cleared and put into deep sleep (`display.close()`).
    Returns True if the banner stayed for the full duration, False if interrupted.
    """
    if stop.is_set():
        log.info("banner: interrupted before start; nothing to display")
        return False
    completed = False
    try:
        display.open()
        if stop.is_set():
            return False
        display.clear()
        if stop.is_set():
            return False
        banner = render_banner((config.width, config.height), qr_data=qr_data)
        display.show(banner)
        log.info("banner: showing for %gs on %s", seconds, config.driver)
        if stop.wait(seconds):
            log.info("banner: interrupted; cleaning up display")
        else:
            completed = True
            log.info("banner: done; cleaning up display")
    finally:
        # TODO(dev-fast-interrupt): TEMPORARY DEVELOPMENT SHORTCUT.
        # On SIGINT/SIGTERM this skips the slow full Clear() refresh and only puts the
        # panel to deep sleep so Ctrl-C returns quickly (the image stays visible until
        # the next run). Before development is finished, restore the proper cleanup:
        # always clear + deep sleep on interruption (or gate the fast path behind an
        # explicit dev-only option and default to clear).
        display.close(clear=not stop.is_set())
    return completed
