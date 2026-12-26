"""Tests for photo discovery and image preparation."""

from __future__ import annotations

from pathlib import Path

from PIL import Image

from ukukhumbula.photos import load_photo, scan_photos


def test_scan_photos_filters_sorts_and_ignores_hidden_and_dirs(tmp_path: Path) -> None:
    for name in ("b.JPG", "a.png", "notes.txt", ".hidden.png"):
        (tmp_path / name).write_bytes(b"x")
    (tmp_path / "subdir.jpg").mkdir()
    assert [path.name for path in scan_photos(tmp_path)] == ["a.png", "b.JPG"]


def test_scan_photos_missing_directory_returns_empty(tmp_path: Path) -> None:
    assert scan_photos(tmp_path / "missing") == []


def test_load_photo_fits_to_panel_size_and_converts_to_rgb(tmp_path: Path) -> None:
    path = tmp_path / "photo.png"
    Image.new("RGBA", (100, 50), (10, 20, 30, 128)).save(path)
    photo = load_photo(path, (32, 16))
    assert photo.size == (32, 16)
    assert photo.mode == "RGB"


def test_load_photo_applies_exif_orientation(tmp_path: Path) -> None:
    path = tmp_path / "phone.png"
    image = Image.new("RGB", (2, 1), "red")
    image.putpixel((1, 0), (0, 0, 255))
    exif = Image.Exif()
    exif[0x0112] = 6  # rotate 90 CW for display
    image.save(path, exif=exif)
    loaded = load_photo(path, (1, 2))
    assert loaded.size == (1, 2)
    assert loaded.getpixel((0, 0)) == (255, 0, 0)
    assert loaded.getpixel((0, 1)) == (0, 0, 255)
