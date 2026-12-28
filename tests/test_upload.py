"""Tests for the generic photo uploader service and its CLI wrapper."""

from __future__ import annotations

import io
import logging
import math
import sys
from pathlib import Path

import pytest
from PIL import Image

from ukukhumbula.config import Config, DisplayConfig, SlideshowConfig
from ukukhumbula.photo_library import get_setting, list_photos, open_library, set_setting
from ukukhumbula.upload import UploadCommand, _UploaderTui
from ukukhumbula.uploader import (
    DisplayFormat,
    DisplayImageConverter,
    ImageAdjustments,
    ImageFormatSupport,
    ImageLoadError,
    PhotoUploader,
    SourceImageLoader,
    UploadFailure,
    UploadReport,
    UploadSourceError,
    VerticalPhotoError,
)

COLOR7 = set(DisplayImageConverter.COLOR7_PALETTE)
BWR = set(DisplayImageConverter.BWR_PALETTE)
GRAY4 = set(DisplayImageConverter.GRAY4_PALETTE)


def _config(
    tmp_path: Path,
    *,
    driver: str = "epd5in65f",
    width: int = 40,
    height: int = 20,
    color_mode: str = "auto",
) -> Config:
    return Config(
        display=DisplayConfig(driver=driver, width=width, height=height, color_mode=color_mode),
        slideshow=SlideshowConfig(
            photos_dir=str(tmp_path / "photos"),
            db_path=str(tmp_path / "data" / "ukukhumbula.db"),
        ),
    )


def _save_sample(path: Path, color: str = "red", size: tuple[int, int] = (80, 60)) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, color).save(path)
    return path


def _image_colors(path: Path) -> set[tuple[int, int, int]]:
    with Image.open(path) as image:
        assert image.mode == "RGB"
        return {color for _, color in image.getcolors(maxcolors=1 << 20)}


class _FakeTTY(io.StringIO):
    def isatty(self) -> bool:
        return True


def test_format_support_includes_common_image_types() -> None:
    extensions = set(ImageFormatSupport.supported_extensions())
    for ext in (
        ".jpg",
        ".jpeg",
        ".png",
        ".webp",
        ".bmp",
        ".gif",
        ".tif",
        ".tiff",
        ".heic",
        ".heif",
        ".avif",
        ".dng",
        ".raw",
        ".cr2",
        ".nef",
        ".arw",
        ".raf",
        ".orf",
        ".rw2",
    ):
        assert ext in extensions
    assert ImageFormatSupport.is_supported("Holiday.JPG")
    assert not ImageFormatSupport.is_supported("notes.txt")
    assert ImageFormatSupport.extension("photo.HEIC") == ".heic"


def test_upload_directory_converts_to_panel_format_and_inserts_db_rows(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    config = _config(tmp_path, width=40, height=20)
    source = tmp_path / "incoming"
    _save_sample(source / "sunset.jpg", "orange", (120, 80))
    _save_sample(source / "Landscape.png", "blue", (90, 30))
    (source / "notes.txt").write_text("not an image")
    (source / ".hidden.jpg").write_bytes(b"ignored")
    uploader = PhotoUploader.from_config(config)

    progress_events: list[tuple[int, int, str]] = []
    with caplog.at_level(logging.INFO, logger="ukukhumbula.uploader"):
        report = uploader.upload_directory(
            source, progress=lambda index, total, name: progress_events.append((index, total, name))
        )

    assert progress_events == [(1, 3, "Landscape.png"), (2, 3, "notes.txt"), (3, 3, "sunset.jpg")]
    assert report.uploaded_count == 2
    assert report.failed_count == 0
    assert report.ignored_count == 1
    assert any("notes.txt" in item for item in report.ignored)
    by_name = {item.filename: item for item in report.uploaded}
    assert set(by_name) == {"sunset.png", "Landscape.png"}
    assert report.skipped_count == 0
    for photo in report.uploaded:
        assert photo.row_inserted is True
        assert isinstance(photo.photo_id, int)
        path = Path(config.slideshow.photos_dir) / photo.filename
        with Image.open(path) as image:
            assert image.size == (40, 20)
        assert _image_colors(path) <= COLOR7
    assert "uploader: uploaded id=" in caplog.text
    connection = open_library(config.slideshow.db_path)
    try:
        rows = {item.filename: item for item in list_photos(connection)}
    finally:
        connection.close()
    assert set(rows) == {"sunset.png", "Landscape.png"}
    for name, uploaded in by_name.items():
        row = rows[name]
        assert row.id == uploaded.photo_id
        assert row.visible is True
        assert row.favorite is False
        assert row.display_count == 0


def test_upload_directory_recursive_includes_subdirectories(tmp_path: Path) -> None:
    config = _config(tmp_path)
    source = tmp_path / "incoming"
    _save_sample(source / "top.jpg")
    _save_sample(source / "nested" / "deep.png")
    uploader = PhotoUploader.from_config(config, recursive=True)

    report = uploader.upload_directory(source)

    assert sorted(item.filename for item in report.uploaded) == ["deep.png", "top.png"]


def test_upload_path_single_file_and_missing_path(tmp_path: Path) -> None:
    config = _config(tmp_path)
    source = _save_sample(tmp_path / "one.jpg", "green")
    uploader = PhotoUploader.from_config(config)

    report = uploader.upload_path(source)

    assert report.uploaded_count == 1
    assert report.uploaded[0].filename == "one.png"
    with pytest.raises(UploadSourceError, match="not found"):
        uploader.upload_path(tmp_path / "missing")


def test_upload_image_and_bytes_api_for_web_reuse(tmp_path: Path) -> None:
    config = _config(tmp_path, width=24, height=16)
    uploader = PhotoUploader.from_config(config)

    from_image = uploader.upload_image(Image.new("RGB", (10, 10), "red"), "web_photo")
    buffer = io.BytesIO()
    Image.new("RGB", (30, 20), "blue").save(buffer, format="PNG")
    from_bytes = uploader.upload_bytes(buffer.getvalue(), "from_web.jpg")

    assert from_image.filename == "web_photo.png"
    assert from_bytes.filename == "from_web.png"
    assert from_image.photo_id != from_bytes.photo_id
    connection = open_library(config.slideshow.db_path)
    try:
        names = {item.filename for item in list_photos(connection)}
    finally:
        connection.close()
    assert names == {"web_photo.png", "from_web.png"}


@pytest.mark.parametrize(
    "kwargs",
    [
        {"brightness": -1},
        {"contrast": math.nan},
        {"sharpness": math.inf},
        {"saturation": -0.1},
    ],
)
def test_image_adjustments_validation_rejects_bad_values(kwargs: dict[str, float]) -> None:
    with pytest.raises(ValueError, match="must be a finite number"):
        ImageAdjustments(**kwargs).validate()


def test_image_adjustments_apply_changes_pixels(tmp_path: Path) -> None:
    image = Image.new("RGB", (20, 10), (100, 150, 200))
    for x in range(10, 20):
        for y in range(10):
            image.putpixel((x, y), (200, 50, 80))
    base = ImageAdjustments().apply(image)
    assert base.tobytes() == image.tobytes()
    bright = ImageAdjustments(brightness=1.5).apply(image)
    assert bright.getpixel((0, 0))[0] > base.getpixel((0, 0))[0]
    gray = ImageAdjustments(saturation=0).apply(image)
    r, g, b = gray.getpixel((0, 0))
    assert r == g == b
    contrasted = ImageAdjustments(contrast=2.0).apply(image)
    assert contrasted.tobytes() != base.tobytes()
    sharpened = ImageAdjustments(sharpness=2.0).apply(image)
    assert sharpened.tobytes() != base.tobytes()


def test_adjustments_applied_during_upload(tmp_path: Path) -> None:
    config = _config(tmp_path, driver="unknown_driver", width=20, height=10, color_mode="color")
    uploader = PhotoUploader.from_config(
        config, adjustments=ImageAdjustments(brightness=1.5, saturation=0)
    )
    photo = uploader.upload_image(Image.new("RGB", (20, 10), (100, 120, 140)), "grey")
    path = Path(config.slideshow.photos_dir) / photo.filename
    with Image.open(path) as image:
        r, g, b = image.getpixel((0, 0))
    assert r == g == b
    assert r > 120


def test_panel_palette_conversions() -> None:
    source = Image.new("RGB", (20, 10), "red")
    source.putpixel((0, 0), (255, 0, 0))
    source.putpixel((1, 0), (255, 255, 255))
    source.putpixel((2, 0), (0, 0, 255))
    size = (20, 10)

    mono = DisplayImageConverter(
        DisplayConfig(driver="epd5in65f", width=20, height=10, color_mode="mono")
    )
    assert mono.format is DisplayFormat.MONO
    mono_image = mono.convert(source)
    assert mono_image.size == size
    assert {c for _, c in mono_image.getcolors(maxcolors=1 << 20)} <= {
        (0, 0, 0),
        (255, 255, 255),
    }

    bwr = DisplayImageConverter(
        DisplayConfig(driver="epd5in65f", width=20, height=10, color_mode="bwr")
    )
    assert bwr.format is DisplayFormat.BWR
    assert {c for _, c in bwr.convert(source).getcolors(maxcolors=1 << 20)} <= BWR

    gray4 = DisplayImageConverter(
        DisplayConfig(driver="epd5in65f", width=20, height=10, color_mode="gray4")
    )
    assert gray4.format is DisplayFormat.GRAY4
    assert {c for _, c in gray4.convert(source).getcolors(maxcolors=1 << 20)} <= GRAY4

    color7 = DisplayImageConverter(
        DisplayConfig(driver="epd5in65f", width=20, height=10, color_mode="auto")
    )
    assert color7.format is DisplayFormat.COLOR7
    assert {c for _, c in color7.convert(source).getcolors(maxcolors=1 << 20)} <= COLOR7

    rgb = DisplayImageConverter(
        DisplayConfig(driver="unknown_driver", width=20, height=10, color_mode="color")
    )
    assert rgb.format is DisplayFormat.RGB
    assert rgb.convert(source).size == size


def test_auto_detects_two_plane_driver(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    package = tmp_path / "waveshare_epd"
    package.mkdir()
    (package / "fake_bwr.py").write_text(
        "class EPD:\n    def display(self, imageblack, imagered):\n        pass\n",
        encoding="utf-8",
    )
    monkeypatch.syspath_prepend(str(tmp_path))
    converter = DisplayImageConverter(
        DisplayConfig(driver="fake_bwr", width=20, height=10, color_mode="auto")
    )
    assert converter.format is DisplayFormat.BWR
    colors = {
        c for _, c in converter.convert(Image.new("RGB", (20, 10), "blue")).getcolors(1 << 20)
    }
    assert colors <= BWR


def test_collision_renaming_and_overwrite_preserves_metadata(tmp_path: Path) -> None:
    config = _config(tmp_path)
    source = _save_sample(tmp_path / "incoming" / "holiday.jpg", "red")
    uploader = PhotoUploader.from_config(config)
    first = uploader.upload_path(source).uploaded[0]
    assert first.filename == "holiday.png"
    connection = open_library(config.slideshow.db_path)
    set_setting(connection, "interval_minutes", "3")
    with connection:
        connection.execute(
            "UPDATE photos SET favorite = 1, display_count = 5 WHERE filename = ?",
            ("holiday.png",),
        )
    connection.close()

    second = uploader.upload_path(source).uploaded[0]
    assert second.filename == "holiday_2.png"
    assert second.photo_id != first.photo_id

    overwrite_uploader = PhotoUploader.from_config(config, overwrite=True)
    third = overwrite_uploader.upload_path(source).uploaded[0]
    assert third.filename == "holiday.png"
    assert third.photo_id == first.photo_id
    assert third.row_inserted is False
    connection = open_library(config.slideshow.db_path)
    try:
        rows = {item.filename: item for item in list_photos(connection)}
    finally:
        connection.close()
    assert set(rows) == {"holiday.png", "holiday_2.png"}
    assert rows["holiday.png"].favorite is True
    assert rows["holiday.png"].display_count == 5


def test_vertical_photos_are_skipped_with_message(tmp_path: Path) -> None:
    config = _config(tmp_path, width=20, height=10)
    source = tmp_path / "incoming"
    vertical = _save_sample(source / "vertical.jpg", "red", (60, 120))
    _save_sample(source / "horizontal.jpg", "green", (120, 60))
    uploader = PhotoUploader.from_config(config)

    report = uploader.upload_directory(source)

    assert report.uploaded_count == 1
    assert report.skipped_count == 1
    assert report.failed_count == 0
    assert report.uploaded[0].filename == "horizontal.png"
    skipped = report.skipped[0]
    assert skipped.source.endswith("vertical.jpg")
    assert "vertical photo skipped" in skipped.reason
    assert "60x120" in skipped.reason
    photos_dir = Path(config.slideshow.photos_dir)
    assert sorted(path.name for path in photos_dir.glob("*.png")) == ["horizontal.png"]
    connection = open_library(config.slideshow.db_path)
    try:
        assert [item.filename for item in list_photos(connection)] == ["horizontal.png"]
    finally:
        connection.close()

    single = uploader.upload_path(vertical)
    assert single.uploaded_count == 0
    assert single.skipped_count == 1
    assert single.failed_count == 0
    assert single.success is True

    with pytest.raises(VerticalPhotoError, match="vertical photo skipped"):
        uploader.upload_image(Image.new("RGB", (10, 20), "red"), "vertical.png")
    buffer = io.BytesIO()
    Image.new("RGB", (10, 20), "red").save(buffer, format="PNG")
    with pytest.raises(VerticalPhotoError, match="vertical photo skipped"):
        uploader.upload_bytes(buffer.getvalue(), "vertical.png")


def test_different_resolution_is_center_cropped(tmp_path: Path) -> None:
    display = DisplayConfig(driver="unknown_driver", width=20, height=20, color_mode="color")
    image = Image.new("RGB", (300, 100), "green")
    for x in range(50):
        for y in range(100):
            image.putpixel((x, y), (255, 0, 0))
            image.putpixel((250 + x, y), (0, 0, 255))

    converted = DisplayImageConverter(display).convert(image)

    assert converted.size == (20, 20)
    colors = {color for _, color in converted.getcolors(maxcolors=1 << 20)}
    assert colors == {(0, 128, 0)}
    uploader = PhotoUploader(
        display=display,
        photos_dir=tmp_path / "photos",
        db_path=tmp_path / "data" / "lib.db",
    )
    photo = uploader.upload_image(image, "wide")
    with Image.open(tmp_path / "photos" / photo.filename) as saved:
        assert saved.size == (20, 20)
        assert {c for _, c in saved.getcolors(maxcolors=1 << 20)} == {(0, 128, 0)}


def test_upload_cli_reports_skipped_vertical_photo(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config_file = tmp_path / "config.ini"
    config_file.write_text(
        "[display]\ndriver = epd5in65f\nwidth = 30\nheight = 20\n"
        "[slideshow]\n"
        f"photos_dir = {tmp_path / 'photos'}\n"
        f"db_path = {tmp_path / 'data' / 'ukukhumbula.db'}\n",
        encoding="utf-8",
    )
    source = tmp_path / "incoming"
    _save_sample(source / "tall.jpg", "red", (40, 80))

    code = UploadCommand(["--config", str(config_file), str(source)]).run()

    captured = capsys.readouterr()
    assert code == 0
    assert "skipped:" in captured.out
    assert "vertical photo skipped" in captured.out
    assert "Summary: 0 uploaded, 1 skipped, 0 ignored, 0 failed" in captured.out
    assert not (tmp_path / "photos" / "tall.png").exists()


def test_upload_cli_wizard_fresh_cleanup_and_prompts(tmp_path: Path) -> None:
    config_file = tmp_path / "config.ini"
    photos_dir = tmp_path / "photos"
    db_path = tmp_path / "data" / "ukukhumbula.db"
    config_file.write_text(
        "[display]\ndriver = epd5in65f\nwidth = 40\nheight = 20\n"
        "[slideshow]\n"
        f"photos_dir = {photos_dir}\n"
        f"db_path = {db_path}\n",
        encoding="utf-8",
    )
    config = Config(
        display=DisplayConfig(driver="epd5in65f", width=40, height=20, color_mode="auto"),
        slideshow=SlideshowConfig(photos_dir=str(photos_dir), db_path=str(db_path)),
    )
    PhotoUploader.from_config(config).upload_image(Image.new("RGB", (80, 40), "red"), "old_photo")
    connection = open_library(db_path)
    set_setting(connection, "interval_minutes", "5")
    connection.close()
    source = tmp_path / "incoming"
    _save_sample(source / "new_photo.jpg", "green", (120, 80))
    stdin = _FakeTTY(f"{source}\n\n3\ny\n1.2\n1.0\n1.0\n0.5\n")
    stdout = _FakeTTY()
    stderr = _FakeTTY()

    code = UploadCommand(
        ["--config", str(config_file)], stdout=stdout, stderr=stderr, stdin=stdin
    ).run()

    assert code == 0
    output = stdout.getvalue()
    for expected in (
        "Input photo file or folder",
        "Include subfolders recursively?",
        "Upload mode:",
        "Choose mode (1/2/3)",
        "Brightness",
        "Contrast",
        "Sharpness",
        "Saturation",
        str(photos_dir),
        "fresh start",
        "Recursive: no",
        "Brightness 1.20",
        "Contrast 1.00",
        "Sharpness 1.00",
        "Saturation 0.50",
    ):
        assert expected in output
    assert sorted(path.name for path in photos_dir.iterdir()) == ["new_photo.png"]
    connection = open_library(db_path)
    try:
        rows = list_photos(connection)
        assert [row.filename for row in rows] == ["new_photo.png"]
        assert rows[0].id == 1
        assert get_setting(connection, "interval_minutes") == "5"
    finally:
        connection.close()


def test_upload_cli_wizard_recursive_append_mode(tmp_path: Path) -> None:
    config_file = tmp_path / "config.ini"
    photos_dir = tmp_path / "photos"
    db_path = tmp_path / "data" / "ukukhumbula.db"
    config_file.write_text(
        "[display]\ndriver = epd5in65f\nwidth = 40\nheight = 20\n"
        "[slideshow]\n"
        f"photos_dir = {photos_dir}\n"
        f"db_path = {db_path}\n",
        encoding="utf-8",
    )
    config = Config(
        display=DisplayConfig(driver="epd5in65f", width=40, height=20, color_mode="auto"),
        slideshow=SlideshowConfig(photos_dir=str(photos_dir), db_path=str(db_path)),
    )
    PhotoUploader.from_config(config).upload_image(Image.new("RGB", (80, 40), "red"), "top")
    source = tmp_path / "incoming"
    _save_sample(source / "top.jpg", "green", (120, 80))
    _save_sample(source / "nested" / "deep.jpg", "blue", (120, 80))
    stdin = _FakeTTY(f"{source}\ny\n1\n\n\n\n\n")
    stdout = _FakeTTY()
    stderr = _FakeTTY()

    code = UploadCommand(
        ["--config", str(config_file)], stdout=stdout, stderr=stderr, stdin=stdin
    ).run()

    assert code == 0
    assert "Mode: append" in stdout.getvalue()
    assert "Recursive: yes" in stdout.getvalue()
    assert sorted(path.name for path in photos_dir.iterdir()) == [
        "deep.png",
        "top.png",
        "top_2.png",
    ]
    connection = open_library(db_path)
    try:
        assert sorted(row.filename for row in list_photos(connection)) == [
            "deep.png",
            "top.png",
            "top_2.png",
        ]
    finally:
        connection.close()


def test_upload_cli_wizard_fresh_cancel_keeps_existing_photos(tmp_path: Path) -> None:
    config_file = tmp_path / "config.ini"
    photos_dir = tmp_path / "photos"
    db_path = tmp_path / "data" / "ukukhumbula.db"
    config_file.write_text(
        "[display]\ndriver = epd5in65f\nwidth = 40\nheight = 20\n"
        "[slideshow]\n"
        f"photos_dir = {photos_dir}\n"
        f"db_path = {db_path}\n",
        encoding="utf-8",
    )
    config = Config(
        display=DisplayConfig(driver="epd5in65f", width=40, height=20, color_mode="auto"),
        slideshow=SlideshowConfig(photos_dir=str(photos_dir), db_path=str(db_path)),
    )
    PhotoUploader.from_config(config).upload_image(Image.new("RGB", (80, 40), "red"), "keep_me")
    source = tmp_path / "incoming"
    _save_sample(source / "new_photo.jpg", "green")
    stdin = _FakeTTY(f"{source}\n\n3\nn\n")
    stdout = _FakeTTY()
    stderr = _FakeTTY()

    code = UploadCommand(
        ["--config", str(config_file)], stdout=stdout, stderr=stderr, stdin=stdin
    ).run()

    assert code == 0
    assert "Upload cancelled" in stdout.getvalue()
    assert sorted(path.name for path in photos_dir.iterdir()) == ["keep_me.png"]
    assert not (photos_dir / "new_photo.png").exists()


def test_upload_cli_requires_source_without_terminal(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config_file = tmp_path / "config.ini"
    config_file.write_text(
        "[display]\ndriver = epd5in65f\nwidth = 40\nheight = 20\n"
        "[slideshow]\n"
        f"photos_dir = {tmp_path / 'photos'}\n"
        f"db_path = {tmp_path / 'data' / 'ukukhumbula.db'}\n",
        encoding="utf-8",
    )

    code = UploadCommand(["--config", str(config_file)]).run()

    assert code == 2
    assert "source path is required" in capsys.readouterr().err


def test_upload_cli_summary_lists_failed_filenames(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config_file = tmp_path / "config.ini"
    config_file.write_text(
        "[display]\ndriver = epd5in65f\nwidth = 40\nheight = 20\n"
        "[slideshow]\n"
        f"photos_dir = {tmp_path / 'photos'}\n"
        f"db_path = {tmp_path / 'data' / 'ukukhumbula.db'}\n",
        encoding="utf-8",
    )
    source = tmp_path / "incoming"
    _save_sample(source / "good.jpg", "green")
    (source / "broken.jpg").write_bytes(b"not an image")

    code = UploadCommand(["--config", str(config_file), str(source)]).run()

    captured = capsys.readouterr()
    assert code == 1
    assert "Summary: 1 uploaded, 0 skipped, 0 ignored, 1 failed" in captured.out
    assert "Failed files (1):" in captured.err
    assert "broken.jpg" in captured.err
    assert (tmp_path / "photos" / "good.png").is_file()


def test_upload_cli_resolves_relative_output_paths_from_config_dir(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    install_dir = tmp_path / "install"
    config_file = install_dir / "config.ini"
    config_file.parent.mkdir(parents=True)
    config_file.write_text(
        "[display]\ndriver = epd5in65f\nwidth = 40\nheight = 20\ncolor_mode = auto\n"
        "[slideshow]\nphotos_dir = photos\ndb_path = data/ukukhumbula.db\n",
        encoding="utf-8",
    )
    source = _save_sample(tmp_path / "incoming" / "holiday.jpg", "blue")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)

    code = UploadCommand(["--config", str(config_file), str(source)]).run()

    assert code == 0
    assert (install_dir / "photos" / "holiday.png").is_file()
    assert (install_dir / "data" / "ukukhumbula.db").is_file()
    assert not (elsewhere / "photos").exists()
    assert not (elsewhere / "data").exists()


def test_corrupt_file_is_reported_as_failed(tmp_path: Path) -> None:
    config = _config(tmp_path)
    source = tmp_path / "incoming"
    source.mkdir()
    (source / "broken.jpg").write_bytes(b"not an image")
    uploader = PhotoUploader.from_config(config)

    report = uploader.upload_directory(source)

    assert report.uploaded_count == 0
    assert report.failed_count == 1
    assert report.failed[0].source.endswith("broken.jpg")
    assert "cannot decode image" in report.failed[0].error
    assert report.success is False


def test_upload_directory_continues_after_unexpected_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = _config(tmp_path)
    source = tmp_path / "incoming"
    _save_sample(source / "good.jpg", "green")
    _save_sample(source / "boom.jpg", "red")
    uploader = PhotoUploader.from_config(config)
    real_upload_file = uploader.upload_file

    def fail_on_boom(path: str | Path) -> object:
        if Path(path).name == "boom.jpg":
            raise RuntimeError("unexpected converter failure")
        return real_upload_file(path)

    monkeypatch.setattr(uploader, "upload_file", fail_on_boom)
    report = uploader.upload_directory(source)

    assert report.uploaded_count == 1
    assert report.uploaded[0].source.endswith("good.jpg")
    assert report.failed_count == 1
    assert report.failed[0].source.endswith("boom.jpg")
    assert "RuntimeError: unexpected converter failure" in report.failed[0].error


def test_isolated_uploader_continues_after_worker_killed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real_python = sys.executable
    fake_python = tmp_path / "fake-python"
    fake_python.write_text(
        f"""#!{real_python}
import json
import os
import signal
import subprocess
import sys

data = sys.stdin.read()
payload = json.loads(data)
if payload["path"].endswith("killme.jpg"):
    os.kill(os.getpid(), signal.SIGKILL)
result = subprocess.run([{real_python!r}, *sys.argv[1:]], input=data, text=True)
raise SystemExit(result.returncode)
""",
        encoding="utf-8",
    )
    fake_python.chmod(0o755)
    config = _config(tmp_path)
    source = tmp_path / "incoming"
    _save_sample(source / "killme.jpg", "red")
    _save_sample(source / "good.jpg", "green")
    uploader = PhotoUploader.from_config(config, isolate_files=True)
    monkeypatch.setattr("ukukhumbula.uploader.sys.executable", str(fake_python))

    report = uploader.upload_directory(source)

    assert report.uploaded_count == 1
    assert report.uploaded[0].source.endswith("good.jpg")
    assert report.failed_count == 1
    assert report.failed[0].source.endswith("killme.jpg")
    assert "SIGKILL" in report.failed[0].error
    assert "out of memory" in report.failed[0].error


def test_uploader_tui_lists_all_failed_files_after_summary() -> None:
    stdout = io.StringIO()
    tui = _UploaderTui(stdout, io.StringIO())
    report = UploadReport(
        skipped=(),
        ignored=(),
        failed=(
            UploadFailure("/home/pi/p/one.jpg", "cannot decode image 'one.jpg': bad"),
            UploadFailure("/home/pi/p/two.heic", "worker process killed by SIGKILL"),
        ),
    )

    tui.finish(report)

    output = stdout.getvalue()
    assert "Summary: 0 uploaded" in output
    assert "2 failed" in output
    assert "Failed files (2):" in output
    assert "/home/pi/p/one.jpg" in output
    assert "/home/pi/p/two.heic" in output
    assert "worker process killed by SIGKILL" in output


def test_missing_optional_codec_gives_helpful_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    loader = SourceImageLoader()
    monkeypatch.setitem(sys.modules, "pillow_heif", None)
    with pytest.raises(ImageLoadError, match="pillow-heif"):
        loader.load(b"heic-bytes", filename="photo.heic")
    monkeypatch.setitem(sys.modules, "rawpy", None)
    with pytest.raises(ImageLoadError, match="rawpy"):
        loader.load(b"raw-bytes", filename="photo.dng")


def test_raw_loader_uses_rawpy(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeRaw:
        def __enter__(self) -> FakeRaw:
            return self

        def __exit__(self, *args: object) -> bool:
            return False

        def postprocess(self, *, use_camera_wb: bool = True) -> object:
            assert use_camera_wb is True
            return object()

    class FakeRawPy:
        @staticmethod
        def imread(path: str) -> FakeRaw:
            return FakeRaw()

    monkeypatch.setitem(sys.modules, "rawpy", FakeRawPy)
    monkeypatch.setattr(
        "ukukhumbula.uploader.Image.fromarray",
        staticmethod(lambda _data: Image.new("RGB", (4, 3), "red")),
    )
    image = SourceImageLoader().load(b"raw-bytes", filename="photo.dng")

    assert image.size == (4, 3)
    assert image.mode == "RGB"


def test_upload_cli_converts_and_reports_id(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config_file = tmp_path / "config.ini"
    photos_dir = tmp_path / "photos"
    db_path = tmp_path / "data" / "ukukhumbula.db"
    config_file.write_text(
        "[display]\n"
        "driver = epd5in65f\nwidth = 30\nheight = 20\ncolor_mode = mono\n"
        "[slideshow]\n"
        f"photos_dir = {photos_dir}\n"
        f"db_path = {db_path}\n",
        encoding="utf-8",
    )
    source = tmp_path / "incoming"
    _save_sample(source / "cli_photo.jpg", "white", (60, 40))

    code = UploadCommand(["--config", str(config_file), str(source), "--brightness", "1.2"]).run()

    captured = capsys.readouterr()
    assert code == 0
    assert "format=mono" in captured.out
    assert "id=1 " in captured.out
    assert "cli_photo.jpg -> cli_photo.png (new)" in captured.out
    assert "Summary: 1 uploaded, 0 skipped, 0 ignored, 0 failed" in captured.out
    out_path = photos_dir / "cli_photo.png"
    assert out_path.is_file()
    with Image.open(out_path) as image:
        assert image.size == (30, 20)
    connection = open_library(db_path)
    try:
        assert [item.filename for item in list_photos(connection)] == ["cli_photo.png"]
    finally:
        connection.close()


def test_upload_cli_invalid_adjustment_returns_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config_file = tmp_path / "config.ini"
    config_file.write_text(
        "[display]\ndriver = epd5in65f\nwidth = 30\nheight = 20\n"
        "[slideshow]\n"
        f"photos_dir = {tmp_path / 'photos'}\n"
        f"db_path = {tmp_path / 'data' / 'ukukhumbula.db'}\n",
        encoding="utf-8",
    )
    source = _save_sample(tmp_path / "incoming" / "photo.jpg")

    code = UploadCommand(["--config", str(config_file), str(source), "--contrast", "-2"]).run()

    assert code == 2
    assert "invalid image adjustment" in capsys.readouterr().err


def test_upload_cli_missing_source_returns_1(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config_file = tmp_path / "config.ini"
    config_file.write_text(
        "[display]\ndriver = epd5in65f\nwidth = 30\nheight = 20\n"
        "[slideshow]\n"
        f"photos_dir = {tmp_path / 'photos'}\n"
        f"db_path = {tmp_path / 'data' / 'ukukhumbula.db'}\n",
        encoding="utf-8",
    )
    code = UploadCommand(["--config", str(config_file), str(tmp_path / "missing")]).run()
    assert code == 1
    assert "source path not found" in capsys.readouterr().err
