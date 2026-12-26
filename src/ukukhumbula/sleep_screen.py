"""Minimal sleep-mode screen: one small text at a random readable position.

The text is shown once when sleep mode starts (at a new random position each time) and
stays on the panel until sleep mode ends; the whole text always fits inside the panel.
"""

from __future__ import annotations

import random

from PIL import Image, ImageDraw

from .banner import BLACK, NORMAL_WEIGHT, WHITE, _fit_font
from .config import DisplayConfig

SLEEP_SCREEN_TEXT = "Sleeping..."
_MAX_FONT_SIZE = 16


class SleepScreenRenderer:
    """Render the small 'Sleeping...' text at a random fully-readable position."""

    TEXT = SLEEP_SCREEN_TEXT

    def __init__(self, config: DisplayConfig, rng: random.Random | None = None) -> None:
        self.config = config
        self.width = config.width
        self.height = config.height
        self.rng = rng if rng is not None else random.Random()
        self.margin = max(4, min(10, min(self.width, self.height) // 50))
        max_text_width = max(1, self.width - 2 * self.margin)
        start_size = max(10, min(_MAX_FONT_SIZE, self.height // 28))
        # Fit the whole text inside the panel width so it is never clipped.
        self.font = _fit_font(self.TEXT, max_text_width, start_size, NORMAL_WEIGHT)
        self.font_size = int(getattr(self.font, "size", start_size))
        bbox = self.font.getbbox(self.TEXT)
        self.text_left = bbox[0]
        self.text_top = bbox[1]
        self.text_width = bbox[2] - bbox[0]
        self.text_height = bbox[3] - bbox[1]
        self.max_x = max(0, self.width - self.text_width - 2 * self.margin)
        self.max_y = max(0, self.height - self.text_height - 2 * self.margin)

    def choose_position(self, previous: tuple[int, int] | None = None) -> tuple[int, int]:
        """Pick a random top-left position inside margins, different from `previous`."""
        x = self.margin + self.rng.randint(0, self.max_x)
        y = self.margin + self.rng.randint(0, self.max_y)
        if (x, y) == previous:
            if self.max_x > 0:
                x = self.margin + ((x - self.margin + 1) % (self.max_x + 1))
            if (x, y) == previous and self.max_y > 0:
                y = self.margin + ((y - self.margin + 1) % (self.max_y + 1))
        return (x, y)

    def render(
        self, previous_position: tuple[int, int] | None = None
    ) -> tuple[Image.Image, tuple[int, int]]:
        """Return a white full-panel image with the small text and its position."""
        position = self.choose_position(previous_position)
        image = Image.new("RGB", (self.width, self.height), WHITE)
        draw = ImageDraw.Draw(image)
        draw.text(
            (position[0] - self.text_left, position[1] - self.text_top),
            self.TEXT,
            font=self.font,
            fill=BLACK,
        )
        return image, position
