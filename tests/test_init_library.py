"""Tests for the install-time photo library initializer CLI."""

from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image

from ukukhumbula import init_library
from ukukhumbula.photo_library import list_photos, open_library


def _write_config(tmp_path: Path, photos_dir: Path, db_path: Path) -> Path:
    config_file = tmp_path / "config.ini"
    config_file.write_text(
        "[display]\n"
        "driver = epd5in65f\nwidth = 600\nheight = 448\ncolor_mode = auto\n"
        "[slideshow]\n"
        f"photos_dir = {photos_dir}\n"
        f"db_path = {db_path}\n",
        encoding="utf-8",
    )
    return config_file


def test_init_library_fresh_creates_empty_photos_dir_and_empty_db(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    photos_dir = tmp_path / "photos"
    db_path = tmp_path / "data" / "ukukhumbula.db"
    config_file = _write_config(tmp_path, photos_dir, db_path)

    assert init_library.main(["--config", str(config_file)]) == 0
    out = capsys.readouterr().out
    assert "photo library ready: 0 photo(s)" in out
    assert photos_dir.is_dir()
    assert list(photos_dir.iterdir()) == []
    assert db_path.is_file()
    connection = open_library(db_path)
    assert list_photos(connection) == []
    connection.close()


def test_init_library_preserves_existing_photos_and_is_idempotent(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    photos_dir = tmp_path / "photos"
    photos_dir.mkdir()
    Image.new("RGB", (40, 30), "green").save(photos_dir / "my_photo.png")
    db_path = tmp_path / "data" / "ukukhumbula.db"
    config_file = _write_config(tmp_path, photos_dir, db_path)

    assert init_library.main(["--config", str(config_file)]) == 0
    assert "photo library ready: 1 photo(s)" in capsys.readouterr().out
    assert init_library.main(["--config", str(config_file)]) == 0
    assert "photo library ready: 1 photo(s)" in capsys.readouterr().out
    connection = open_library(db_path)
    assert [item.filename for item in list_photos(connection)] == ["my_photo.png"]
    connection.close()


def test_init_library_invalid_config_returns_2(tmp_path: Path) -> None:
    bad = tmp_path / "bad.ini"
    bad.write_text("[display]\ndriver = epd5in65f\nwidth = nope\nheight = 448\n")
    assert init_library.main(["--config", str(bad)]) == 2
