"""Tests for banner rendering and the show/cleanup lifecycle."""

from __future__ import annotations

import logging
import threading
import time

import pytest

from ukukhumbula.banner import (
    BANNER_LINES,
    BANNER_TITLE,
    BLACK,
    BODY_WEIGHT,
    BOLD_WEIGHT,
    EMPTY_SUBTITLE,
    EMPTY_TITLE,
    FONT_DIR,
    FONT_FILE,
    ORANGE,
    PALETTE,
    SUBTITLE_FIRST,
    SUBTITLE_SECOND,
    WHITE,
    _fit_font,
    _fit_rich_size,
    render_banner,
    render_no_photos,
    render_qr,
    show_banner,
)
from ukukhumbula.config import DisplayConfig


def test_banner_defaults_use_required_copy() -> None:
    assert BANNER_TITLE == "Memorias 3"
    assert tuple(BANNER_LINES) == (
        "Project Ukukhumbula",
        "Designed and Built by Ujjal Dey.",
    )


SAMPLE_QR_URL = "http://photo-frame.local/"


def test_render_banner_uses_panel_size_and_palette() -> None:
    image = render_banner((600, 448), qr_data=SAMPLE_QR_URL)

    assert image.mode == "RGB"
    assert image.size == (600, 448)
    # Top stripe starts with black, bottom stripe is reversed (starts with orange).
    assert image.getpixel((0, 0)) == BLACK
    assert image.getpixel((0, 447)) == ORANGE
    colors = {color for _, color in image.getcolors(maxcolors=1 << 20)}
    for color in PALETTE:
        assert color in colors
    assert WHITE in colors


def test_render_banner_headline_and_attribution_sizes() -> None:
    inner_width = 600 - 2 * (600 // 32)
    title_width = min(inner_width, int(600 * 0.82))
    title_font = _fit_font(BANNER_TITLE, title_width, int(448 * 0.40), BOLD_WEIGHT)
    line1_size = _fit_rich_size(SUBTITLE_FIRST, inner_width, int(448 * 0.043))
    line2_size = _fit_rich_size(SUBTITLE_SECOND, inner_width, max(8, int(line1_size * 0.74)))
    assert title_font.size > 60
    assert title_font.size > line1_size > line2_size
    assert BODY_WEIGHT < BOLD_WEIGHT


def test_only_alkatra_font_is_bundled() -> None:
    assert (FONT_DIR / FONT_FILE).is_file()
    assert sorted(path.name for path in FONT_DIR.glob("*.ttf")) == [FONT_FILE]


def test_render_qr_is_crisp_black_and_white_square() -> None:
    qr = render_qr(SAMPLE_QR_URL, 150)
    assert qr.mode == "RGB"
    assert qr.width == qr.height
    assert 60 <= qr.width <= 150
    colors = {color for _, color in qr.getcolors(maxcolors=16)}
    assert colors == {BLACK, WHITE}


def test_render_banner_includes_centered_qr_below_header() -> None:
    image = render_banner((600, 448), qr_data=SAMPLE_QR_URL)
    qr = render_qr(SAMPLE_QR_URL, min(int(600 * 0.22), int(448 * 0.30)))
    left = (600 - qr.width) // 2
    top = int(448 * 0.50)
    cropped = image.crop((left, top, left + qr.width, top + qr.height))
    assert cropped.tobytes() == qr.tobytes()


def test_render_banner_draws_version_as_last_line() -> None:
    without_version = render_banner((600, 448), qr_data=SAMPLE_QR_URL, version="")
    with_version = render_banner((600, 448), qr_data=SAMPLE_QR_URL, version="0.0.11")
    assert with_version.tobytes() != without_version.tobytes()
    bottom_text = with_version.crop((0, 380, 600, 430))
    colors = bottom_text.getcolors(maxcolors=1 << 20)
    assert colors is not None
    assert any(color == BLACK for _, color in colors)


def test_render_banner_uses_custom_qr_data() -> None:
    url = "http://photo-frame.local/"
    image = render_banner((600, 448), qr_data=url)
    qr = render_qr(url, min(int(600 * 0.22), int(448 * 0.30)))
    left = (600 - qr.width) // 2
    top = int(448 * 0.50)
    cropped = image.crop((left, top, left + qr.width, top + qr.height))
    assert cropped.tobytes() == qr.tobytes()


@pytest.mark.parametrize("size", [(0, 448), (600, 0), (-1, 10)])
def test_render_banner_rejects_bad_size(size: tuple[int, int]) -> None:
    with pytest.raises(ValueError):
        render_banner(size, qr_data=SAMPLE_QR_URL)


def test_render_no_photos_message_screen() -> None:
    assert EMPTY_TITLE == "No photos found"
    assert EMPTY_SUBTITLE == "Add photos to get started"
    image = render_no_photos((600, 448))
    assert image.mode == "RGB" and image.size == (600, 448)
    # Simple plain screen: white background, no stripes/decorations.
    assert image.getpixel((0, 0)) == WHITE
    assert image.getpixel((0, 447)) == WHITE
    assert image.getpixel((599, 0)) == WHITE
    assert image.getpixel((0, 200)) == WHITE
    # Plain regular text is drawn in black in the centre region.
    center_region = image.crop((100, 130, 500, 310))
    assert any(color == BLACK for _, color in center_region.getcolors(maxcolors=1 << 20))


@pytest.mark.parametrize("size", [(0, 448), (600, 0), (-1, 10)])
def test_render_no_photos_rejects_bad_size(size: tuple[int, int]) -> None:
    with pytest.raises(ValueError):
        render_no_photos(size)


def test_show_banner_full_duration_cleans_up(
    recording_display, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO, logger="ukukhumbula.banner"):
        completed = show_banner(
            recording_display, DisplayConfig(), 0.02, threading.Event(), qr_data=SAMPLE_QR_URL
        )

    assert completed is True
    assert recording_display.calls == ["open", "clear", "show", "close"]
    shown = recording_display.images[0]
    assert shown.size == (600, 448)
    assert shown.mode == "RGB"
    assert "banner: showing for 0.02s on epd5in65f" in caplog.text
    assert "banner: done; cleaning up display" in caplog.text


def test_show_banner_interrupted_cleans_up(recording_display) -> None:
    stop = threading.Event()
    timer = threading.Timer(0.05, stop.set)
    started = time.monotonic()
    timer.start()
    try:
        completed = show_banner(recording_display, DisplayConfig(), 30, stop, qr_data=SAMPLE_QR_URL)
    finally:
        timer.cancel()
    assert completed is False
    assert time.monotonic() - started < 5
    assert recording_display.calls == ["open", "clear", "show", "close"]


def test_show_banner_stop_before_start_does_not_touch_display(recording_display) -> None:
    stop = threading.Event()
    stop.set()
    assert show_banner(recording_display, DisplayConfig(), 10, stop, qr_data=SAMPLE_QR_URL) is False
    assert recording_display.calls == []


def test_show_banner_cleans_up_on_error(recording_display) -> None:
    recording_display.fail_on = "show"
    with pytest.raises(RuntimeError, match="simulated failure in show"):
        show_banner(
            recording_display, DisplayConfig(), 0.01, threading.Event(), qr_data=SAMPLE_QR_URL
        )
    assert recording_display.calls == ["open", "clear", "close"]
