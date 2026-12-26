"""Tests for the small sleep-mode screen renderer."""

from __future__ import annotations

import random

from PIL import Image, ImageChops

from ukukhumbula.config import DisplayConfig
from ukukhumbula.sleep_screen import SLEEP_SCREEN_TEXT, SleepScreenRenderer


def _ink_bbox(image: Image.Image) -> tuple[int, int, int, int] | None:
    background = Image.new("RGB", image.size, (255, 255, 255))
    return ImageChops.difference(image, background).getbbox()


def test_sleep_screen_uses_small_text_fully_inside_panel() -> None:
    assert SLEEP_SCREEN_TEXT == "Sleeping..."
    renderer = SleepScreenRenderer(DisplayConfig(width=600, height=448), random.Random(0))
    image, position = renderer.render()
    assert image.mode == "RGB" and image.size == (600, 448)
    assert renderer.font_size == 16
    assert renderer.text_width <= 600 - 2 * renderer.margin
    assert renderer.text_height < 448 // 10
    bbox = _ink_bbox(image)
    assert bbox is not None
    left, top, right, bottom = bbox
    assert left >= renderer.margin and top >= renderer.margin
    assert right <= 600 - renderer.margin and bottom <= 448 - renderer.margin
    # The whole text is on the panel at the chosen position (readable).
    assert abs(left - position[0]) <= 2 and abs(top - position[1]) <= 2
    assert right - left <= renderer.text_width + 2
    assert bottom - top <= renderer.text_height + 2


def test_sleep_screen_position_is_random_but_changes_inside_margins() -> None:
    renderer = SleepScreenRenderer(DisplayConfig(width=600, height=448), random.Random(7))
    first = renderer.choose_position()
    second = renderer.choose_position(previous=first)
    third = renderer.choose_position(previous=second)
    assert first != second
    assert second != third
    for x, y in (first, second, third):
        assert renderer.margin <= x <= 600 - renderer.margin - renderer.text_width
        assert renderer.margin <= y <= 448 - renderer.margin - renderer.text_height


def test_sleep_screen_handles_tiny_panel() -> None:
    renderer = SleepScreenRenderer(DisplayConfig(width=24, height=16), random.Random(1))
    image, position = renderer.render()
    assert image.size == (24, 16)
    assert position[0] >= renderer.margin and position[1] >= renderer.margin
    assert renderer.font_size <= 10
