"""Tests for the SQLite photo library: schema, seeding, metadata, settings, selection."""

from __future__ import annotations

import random
from pathlib import Path

from PIL import Image

from ukukhumbula.photo_library import (
    DEFAULT_BANNER_SECONDS,
    DEFAULT_INTERVAL_MINUTES,
    DEFAULT_SHOW_BANNER,
    SEED_SHOW_BANNER,
    SETTING_BANNER_SECONDS,
    SETTING_INTERVAL_MINUTES,
    SETTING_SHOW_BANNER,
    SETTING_SLEEP_ENABLED,
    SETTING_SLEEP_END,
    SETTING_SLEEP_START,
    PhotoCounts,
    count_photos,
    ensure_library,
    get_banner_seconds,
    get_favorites_only_hours,
    get_interval_minutes,
    get_setting,
    get_show_banner,
    get_sleep_enabled,
    get_sleep_schedule,
    get_slideshow_order,
    has_visible_favorite,
    increment_display_count,
    list_photos,
    list_photos_page,
    open_library,
    pick_next_photo,
    set_setting,
    sync_photos,
    update_photo_metadata,
)


def _photo(directory: Path, name: str, color: str = "red") -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    Image.new("RGB", (16, 12), color).save(path)
    return path


def _tables(connection) -> set[str]:
    rows = connection.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
    ).fetchall()
    return {str(row["name"]) for row in rows}


def _triggers(connection) -> set[str]:
    rows = connection.execute("SELECT name FROM sqlite_master WHERE type='trigger'").fetchall()
    return {str(row["name"]) for row in rows}


def test_open_library_creates_only_photos_and_settings_tables(tmp_path: Path) -> None:
    connection = open_library(tmp_path / "data" / "lib.db")
    assert _tables(connection) == {"photos", "settings"}
    photo_columns = {row["name"] for row in connection.execute("PRAGMA table_info(photos)")}
    assert photo_columns == {
        "id",
        "filename",
        "visible",
        "favorite",
        "display_count",
        "created_at",
        "updated_at",
    }
    settings_columns = {row["name"] for row in connection.execute("PRAGMA table_info(settings)")}
    assert settings_columns == {"key", "value", "created_at", "updated_at"}
    assert _triggers(connection) == {"photos_set_updated_at", "settings_set_updated_at"}


def test_fresh_library_has_no_photos_and_creates_empty_photos_dir(tmp_path: Path) -> None:
    db_path = tmp_path / "data" / "lib.db"
    photos_dir = tmp_path / "photos"

    connection = ensure_library(db_path, photos_dir)

    assert photos_dir.is_dir()
    assert list(photos_dir.iterdir()) == []
    assert list_photos(connection) == []
    assert get_setting(connection, SETTING_INTERVAL_MINUTES) == str(DEFAULT_INTERVAL_MINUTES)
    assert get_interval_minutes(connection) == DEFAULT_INTERVAL_MINUTES
    assert get_setting(connection, SETTING_BANNER_SECONDS) == str(DEFAULT_BANNER_SECONDS)
    assert get_banner_seconds(connection) == DEFAULT_BANNER_SECONDS
    assert DEFAULT_SHOW_BANNER is True
    assert SEED_SHOW_BANNER is True
    assert get_setting(connection, SETTING_SHOW_BANNER) == "1"
    assert get_show_banner(connection) is True
    # Sleep schedule seeded: enabled=true, 01:00-07:00.
    assert get_setting(connection, SETTING_SLEEP_ENABLED) == "1"
    assert get_setting(connection, SETTING_SLEEP_START) == "01:00"
    assert get_setting(connection, SETTING_SLEEP_END) == "07:00"
    assert get_sleep_enabled(connection) is True
    schedule = get_sleep_schedule(connection)
    assert schedule.enabled is True
    assert schedule.label == "01:00-07:00"
    assert get_setting(connection, "photo_history_limit") == "10"
    assert get_setting(connection, "favorites_only_hours") == "6.0"
    assert get_favorites_only_hours(connection) == 6.0
    assert get_setting(connection, "slideshow_order") == "fair"
    assert get_slideshow_order(connection) == "fair"


def test_sleep_settings_validation_and_custom_values(tmp_path: Path) -> None:
    connection = open_library(tmp_path / "lib.db")
    assert get_sleep_enabled(connection) is True
    set_setting(connection, SETTING_SLEEP_ENABLED, "off")
    assert get_sleep_enabled(connection) is False
    set_setting(connection, SETTING_SLEEP_ENABLED, "maybe")
    assert get_sleep_enabled(connection) is True
    set_setting(connection, SETTING_SLEEP_START, "23:30")
    set_setting(connection, SETTING_SLEEP_END, "06:15")
    schedule = get_sleep_schedule(connection)
    assert schedule.start.strftime("%H:%M") == "23:30"
    assert schedule.end.strftime("%H:%M") == "06:15"
    set_setting(connection, SETTING_SLEEP_START, "bad")
    assert get_sleep_schedule(connection).start.strftime("%H:%M") == "01:00"


def test_first_run_creates_db_tables_and_seeds_rows_from_photos_dir(tmp_path: Path) -> None:
    photos_dir = tmp_path / "photos"
    _photo(photos_dir, "a.png")
    _photo(photos_dir, "b.png")
    db_path = tmp_path / "data" / "lib.db"

    connection = ensure_library(db_path, photos_dir)

    assert db_path.is_file()
    assert _tables(connection) == {"photos", "settings"}
    items = list_photos(connection)
    assert [item.filename for item in items] == ["a.png", "b.png"]
    assert all(item.visible and not item.favorite and item.display_count == 0 for item in items)
    for item in items:
        assert item.created_at.endswith("Z") and item.updated_at.endswith("Z")
    assert get_setting(connection, SETTING_INTERVAL_MINUTES) == str(DEFAULT_INTERVAL_MINUTES)
    assert get_interval_minutes(connection) == DEFAULT_INTERVAL_MINUTES
    assert get_setting(connection, SETTING_BANNER_SECONDS) == str(DEFAULT_BANNER_SECONDS)
    assert get_banner_seconds(connection) == DEFAULT_BANNER_SECONDS
    assert DEFAULT_SHOW_BANNER is True
    assert SEED_SHOW_BANNER is True
    assert get_setting(connection, SETTING_SHOW_BANNER) == "1"
    assert get_show_banner(connection) is True


def test_existing_metadata_settings_preserved_and_files_synced(tmp_path: Path) -> None:
    photos_dir = tmp_path / "photos"
    db_path = tmp_path / "data" / "lib.db"
    _photo(photos_dir, "a.png")
    _photo(photos_dir, "b.png")
    connection = ensure_library(db_path, photos_dir)
    with connection:
        connection.execute(
            "UPDATE photos SET favorite = 1, visible = 0, display_count = 4 "
            "WHERE filename = 'a.png'"
        )
    set_setting(connection, SETTING_INTERVAL_MINUTES, "12.5")
    set_setting(connection, SETTING_SHOW_BANNER, "1")
    connection.close()

    (photos_dir / "b.png").unlink()
    _photo(photos_dir, "c.png")
    connection = ensure_library(db_path, photos_dir)
    items = {item.filename: item for item in list_photos(connection)}
    assert sorted(items) == ["a.png", "c.png"]
    assert items["a.png"].favorite is True
    assert items["a.png"].visible is False
    assert items["a.png"].display_count == 4
    assert items["c.png"].visible is True
    assert items["c.png"].display_count == 0
    assert get_interval_minutes(connection) == 12.5
    assert get_show_banner(connection) is True


def test_created_at_preserved_and_updated_at_bumped_on_update(tmp_path: Path) -> None:
    connection = open_library(tmp_path / "lib.db")
    with connection:
        connection.execute("INSERT INTO photos (filename) VALUES ('a.png')")
        connection.execute("INSERT INTO settings (key, value) VALUES ('interval_minutes', '30')")
    photo = list_photos(connection)[0]

    # Force a visible timestamp difference so the bump is detectable.
    old = "2000-01-01T00:00:00.000Z"
    with connection:
        connection.execute("UPDATE photos SET updated_at = ? WHERE id = ?", (old, photo.id))
        connection.execute("UPDATE photos SET display_count = 1 WHERE id = ?", (photo.id,))
    updated = list_photos(connection)[0]
    assert updated.created_at == photo.created_at
    assert old < updated.updated_at

    old_setting = connection.execute(
        "SELECT created_at FROM settings WHERE key = 'interval_minutes'"
    ).fetchone()["created_at"]
    with connection:
        connection.execute(
            "UPDATE settings SET updated_at = ? WHERE key = 'interval_minutes'", (old,)
        )
        connection.execute("UPDATE settings SET value = '5' WHERE key = 'interval_minutes'")
    row = connection.execute(
        "SELECT created_at, updated_at FROM settings WHERE key = 'interval_minutes'"
    ).fetchone()
    assert row["created_at"] == old_setting
    assert old < row["updated_at"]


def test_sync_photos_missing_directory_leaves_library_unchanged(tmp_path: Path) -> None:
    connection = open_library(tmp_path / "lib.db")
    with connection:
        connection.execute("INSERT INTO photos (filename) VALUES ('a.png')")
    assert sync_photos(connection, tmp_path / "missing") == []
    assert [item.filename for item in list_photos(connection)] == ["a.png"]


def test_settings_validation_and_increment(tmp_path: Path) -> None:
    connection = open_library(tmp_path / "lib.db")
    assert get_interval_minutes(connection) == DEFAULT_INTERVAL_MINUTES
    assert get_banner_seconds(connection) == DEFAULT_BANNER_SECONDS
    assert get_show_banner(connection) is DEFAULT_SHOW_BANNER

    set_setting(connection, SETTING_INTERVAL_MINUTES, "not-a-number")
    assert get_interval_minutes(connection) == DEFAULT_INTERVAL_MINUTES
    set_setting(connection, SETTING_INTERVAL_MINUTES, "-5")
    assert get_interval_minutes(connection) == DEFAULT_INTERVAL_MINUTES
    set_setting(connection, SETTING_INTERVAL_MINUTES, "2.5")
    assert get_interval_minutes(connection) == 2.5

    set_setting(connection, SETTING_BANNER_SECONDS, "0")
    assert get_banner_seconds(connection) == DEFAULT_BANNER_SECONDS
    set_setting(connection, SETTING_BANNER_SECONDS, "7.5")
    assert get_banner_seconds(connection) == 7.5

    for raw, expected in (
        ("1", True),
        ("true", True),
        ("YES", True),
        ("0", False),
        ("false", False),
        ("off", False),
        ("maybe", DEFAULT_SHOW_BANNER),
    ):
        set_setting(connection, SETTING_SHOW_BANNER, raw)
        assert get_show_banner(connection) is expected

    with connection:
        connection.execute("INSERT INTO photos (filename) VALUES ('a.png')")
    item = list_photos(connection)[0]
    assert increment_display_count(connection, item.id) == 1
    assert increment_display_count(connection, item.id) == 2
    assert list_photos(connection)[0].display_count == 2


def test_update_photo_metadata_visibility_and_favorite(tmp_path: Path) -> None:
    connection = open_library(tmp_path / "lib.db")
    with connection:
        connection.execute("INSERT INTO photos (filename) VALUES ('a.png')")
    updated = update_photo_metadata(connection, 1, visible=False, favorite=True)
    assert updated is not None
    assert updated.visible is False and updated.favorite is True
    assert updated.display_count == 0
    updated = update_photo_metadata(connection, 1, visible=True)
    assert updated is not None and updated.visible is True and updated.favorite is True
    assert update_photo_metadata(connection, 999, favorite=True) is None


def test_pick_next_photo_prioritizes_least_shown_and_skips_hidden(tmp_path: Path) -> None:
    connection = open_library(tmp_path / "lib.db")
    with connection:
        connection.executemany(
            "INSERT INTO photos (filename, visible, favorite, display_count) VALUES (?, ?, ?, ?)",
            [
                ("a.png", 1, 0, 0),
                ("b.png", 1, 1, 1),
                ("c.png", 1, 0, 2),
                ("hidden.png", 0, 0, 0),
            ],
        )
    rng = random.Random(1)
    picks = [pick_next_photo(connection, rng=rng) for _ in range(5)]
    assert [item.filename for item in picks] == ["a.png"] * 5

    with connection:
        connection.execute("UPDATE photos SET display_count = 3 WHERE visible = 1")
    picked_names = {pick_next_photo(connection, rng=rng).filename for _ in range(30)}
    assert picked_names == {"a.png", "b.png", "c.png"}
    assert pick_next_photo(connection, rng=rng, exclude_ids={1, 2, 3}) is None
    assert pick_next_photo(connection, rng=rng, exclude_ids={1, 2}).filename == "c.png"


def test_pick_next_photo_fair_distribution(tmp_path: Path) -> None:
    connection = open_library(tmp_path / "lib.db")
    with connection:
        connection.executemany(
            "INSERT INTO photos (filename) VALUES (?)",
            [("a.png",), ("b.png",), ("c.png",), ("d.png",)],
        )
    rng = random.Random(42)
    for _ in range(40):
        item = pick_next_photo(connection, rng=rng)
        assert item is not None
        increment_display_count(connection, item.id)
    counts = [item.display_count for item in list_photos(connection)]
    assert counts == [10, 10, 10, 10]


def test_pick_next_photo_favorites_only(tmp_path: Path) -> None:
    connection = open_library(tmp_path / "lib.db")
    with connection:
        connection.executemany(
            "INSERT INTO photos (filename, visible, favorite, display_count) VALUES (?, ?, ?, ?)",
            [
                ("a.png", 1, 0, 0),
                ("b.png", 1, 1, 0),
                ("c.png", 1, 1, 1),
                ("hidden.png", 0, 1, 0),
            ],
        )
    rng = random.Random(1)
    picks = [pick_next_photo(connection, rng=rng, favorites_only=True) for _ in range(5)]
    assert [item.filename for item in picks] == ["b.png"] * 5
    with connection:
        connection.execute("UPDATE photos SET favorite = 0")
    assert pick_next_photo(connection, rng=rng, favorites_only=True) is None
    assert pick_next_photo(connection, rng=rng) is not None


def test_slideshow_order_sequential_and_newest(tmp_path: Path) -> None:
    connection = open_library(tmp_path / "lib.db")
    with connection:
        connection.executemany(
            "INSERT INTO photos (filename) VALUES (?)",
            [("b.png",), ("c.png",), ("a.png",)],
        )
    ids = {item.filename: item.id for item in list_photos(connection)}
    seq = []
    after = None
    for _ in range(4):
        item = pick_next_photo(connection, order="sequential", after_photo_id=after)
        assert item is not None
        seq.append(item.filename)
        after = item.id
    assert seq == ["a.png", "b.png", "c.png", "a.png"]

    newest = []
    after = None
    for _ in range(4):
        item = pick_next_photo(connection, order="newest", after_photo_id=after)
        assert item is not None
        newest.append(item.filename)
        after = item.id
    assert newest == ["a.png", "c.png", "b.png", "a.png"]
    assert ids["b.png"] < ids["c.png"] < ids["a.png"]

    set_setting(connection, "slideshow_order", "bogus")
    assert get_slideshow_order(connection) == "fair"


def test_pick_next_photo_none_when_no_visible(tmp_path: Path) -> None:
    connection = open_library(tmp_path / "lib.db")
    with connection:
        connection.execute("INSERT INTO photos (filename, visible) VALUES ('hidden.png', 0)")
    assert pick_next_photo(connection, rng=random.Random(1)) is None


def test_photo_counts_and_sql_pagination_search_filters(tmp_path: Path) -> None:
    connection = open_library(tmp_path / "lib.db")
    with connection:
        connection.executemany(
            "INSERT INTO photos (filename, visible, favorite) VALUES (?, ?, ?)",
            [
                ("beach_1.png", 1, 0),
                ("beach_2.png", 1, 1),
                ("mountain.png", 1, 0),
                ("hidden.png", 0, 1),
            ],
        )
    assert count_photos(connection) == PhotoCounts(total=4, visible=3, favorite=2)
    assert has_visible_favorite(connection) is True

    items, page, total = list_photos_page(connection, page=1, page_size=2)
    assert [item.filename for item in items] == ["beach_1.png", "beach_2.png"]
    assert page == 1 and total == 4

    items, page, total = list_photos_page(connection, page=99, page_size=2)
    assert [item.filename for item in items] == ["hidden.png", "mountain.png"]
    assert page == 2 and total == 4

    items, page, total = list_photos_page(connection, search="BEACH")
    assert [item.filename for item in items] == ["beach_1.png", "beach_2.png"]
    assert total == 2

    items, page, total = list_photos_page(connection, search="4")
    assert [item.filename for item in items] == ["hidden.png"]

    items, page, total = list_photos_page(connection, photo_filter="hidden")
    assert [item.filename for item in items] == ["hidden.png"]

    items, page, total = list_photos_page(connection, photo_filter="favorite")
    assert [item.filename for item in items] == ["beach_2.png", "hidden.png"]

    with connection:
        connection.execute("UPDATE photos SET favorite = 0")
    assert has_visible_favorite(connection) is False
