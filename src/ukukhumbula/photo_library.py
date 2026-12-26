"""SQLite photo library: schema, first-run seeding, metadata, settings and selection."""

from __future__ import annotations

import logging
import random
import sqlite3
from collections.abc import Collection
from dataclasses import dataclass
from pathlib import Path

from .photos import scan_photos

log = logging.getLogger("ukukhumbula.photo_library")

SCHEMA = """
CREATE TABLE IF NOT EXISTS photos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    filename TEXT NOT NULL UNIQUE,
    visible INTEGER NOT NULL DEFAULT 1 CHECK (visible IN (0, 1)),
    favorite INTEGER NOT NULL DEFAULT 0 CHECK (favorite IN (0, 1)),
    display_count INTEGER NOT NULL DEFAULT 0 CHECK (display_count >= 0),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);
CREATE TRIGGER IF NOT EXISTS photos_set_updated_at
AFTER UPDATE ON photos
FOR EACH ROW
WHEN NEW.updated_at = OLD.updated_at
BEGIN
    UPDATE photos SET updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE id = NEW.id;
END;
CREATE TRIGGER IF NOT EXISTS settings_set_updated_at
AFTER UPDATE ON settings
FOR EACH ROW
WHEN NEW.updated_at = OLD.updated_at
BEGIN
    UPDATE settings SET updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE key = NEW.key;
END;
"""
DEFAULT_INTERVAL_MINUTES = 1.0
DEFAULT_BANNER_SECONDS = 10.0
DEFAULT_SHOW_BANNER = True
# First-run seed value for settings.show_banner. The intended seed is True, but it is
# seeded as False for now per the user's request; flip back to True when the banner
# should be shown by default again.
SEED_SHOW_BANNER = False
SETTING_INTERVAL_MINUTES = "interval_minutes"
SETTING_BANNER_SECONDS = "banner_seconds"
SETTING_SHOW_BANNER = "show_banner"
_TRUTHY = {"1", "true", "yes", "on"}
_FALSY = {"0", "false", "no", "off"}


@dataclass(frozen=True)
class PhotoItem:
    """One photo's metadata row from the SQLite photo library."""

    id: int
    filename: str
    visible: bool
    favorite: bool
    display_count: int
    created_at: str = ""
    updated_at: str = ""


def _row_to_photo(row: sqlite3.Row) -> PhotoItem:
    return PhotoItem(
        id=int(row["id"]),
        filename=str(row["filename"]),
        visible=bool(row["visible"]),
        favorite=bool(row["favorite"]),
        display_count=int(row["display_count"]),
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


def open_library(db_path: str | Path) -> sqlite3.Connection:
    """Open (and if needed create) the SQLite database with photos + settings tables."""
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.executescript(SCHEMA)
    connection.commit()
    return connection


def get_setting(connection: sqlite3.Connection, key: str, default: str | None = None) -> str | None:
    """Return a value from the settings table, or `default` if missing."""
    row = connection.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return str(row["value"]) if row is not None else default


def set_setting(connection: sqlite3.Connection, key: str, value: str) -> None:
    """Insert or update a settings value."""
    with connection:
        connection.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value, "
            "updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')",
            (key, str(value)),
        )


def _get_positive_float(connection: sqlite3.Connection, key: str, default: float) -> float:
    raw = get_setting(connection, key)
    if raw is None:
        return default
    try:
        value = float(raw)
    except ValueError:
        log.warning("invalid settings.%s value %r; using %g", key, raw, default)
        return default
    if value <= 0:
        log.warning("settings.%s must be > 0, got %r; using %g", key, raw, default)
        return default
    return value


def get_interval_minutes(
    connection: sqlite3.Connection, default: float = DEFAULT_INTERVAL_MINUTES
) -> float:
    """Slideshow interval in minutes from DB settings; falls back to `default` if invalid."""
    return _get_positive_float(connection, SETTING_INTERVAL_MINUTES, default)


def get_banner_seconds(
    connection: sqlite3.Connection, default: float = DEFAULT_BANNER_SECONDS
) -> float:
    """Banner duration in seconds from DB settings; falls back to `default` if invalid."""
    return _get_positive_float(connection, SETTING_BANNER_SECONDS, default)


def get_show_banner(connection: sqlite3.Connection, default: bool = DEFAULT_SHOW_BANNER) -> bool:
    """Whether to show the startup banner (DB setting `show_banner`, boolean)."""
    raw = get_setting(connection, SETTING_SHOW_BANNER)
    if raw is None:
        return default
    value = raw.strip().lower()
    if value in _TRUTHY:
        return True
    if value in _FALSY:
        return False
    log.warning("invalid settings.%s value %r; using %s", SETTING_SHOW_BANNER, raw, default)
    return default


def sync_photos(connection: sqlite3.Connection, photos_dir: str | Path) -> list[str]:
    """Add rows for new photo files, remove rows whose files are gone.

    Existing metadata (visible, favorite, display_count) is preserved. If the photos
    directory does not exist the library is left unchanged. Returns added filenames.
    """
    directory = Path(photos_dir)
    if not directory.is_dir():
        log.warning("photos directory %s does not exist; library unchanged", directory)
        return []
    names = {path.name for path in scan_photos(directory)}
    existing = {str(row["filename"]) for row in connection.execute("SELECT filename FROM photos")}
    added = sorted(names - existing)
    removed = sorted(existing - names)
    with connection:
        connection.executemany(
            "INSERT INTO photos (filename) VALUES (?)", [(name,) for name in added]
        )
        connection.executemany(
            "DELETE FROM photos WHERE filename = ?", [(name,) for name in removed]
        )
    return added


def ensure_library(db_path: str | Path, photos_dir: str | Path) -> sqlite3.Connection:
    """Create DB + tables and an empty photos folder on first run; sync photo rows.

    A fresh installation has **no photos**: the SQLite `photos` table starts empty and
    the `photos/` directory is created empty (no sample images are generated). Every
    photo file the user later places in `photos_dir` gets a row with default metadata
    (visible=1, favorite=0, display_count=0); files missing from disk are removed from
    the table while existing metadata/settings are preserved. Default settings are
    inserted into `settings` (`interval_minutes = 1`, `banner_seconds = 10`,
    `show_banner` seeded from `SEED_SHOW_BANNER` = false for now).
    """
    directory = Path(photos_dir)
    if not directory.exists():
        directory.mkdir(parents=True, exist_ok=True)
        log.info("created empty photos directory %s", directory)
    connection = open_library(db_path)
    defaults = {
        SETTING_INTERVAL_MINUTES: str(DEFAULT_INTERVAL_MINUTES),
        SETTING_BANNER_SECONDS: str(DEFAULT_BANNER_SECONDS),
        SETTING_SHOW_BANNER: "1" if SEED_SHOW_BANNER else "0",
    }
    for key, value in defaults.items():
        if get_setting(connection, key) is None:
            set_setting(connection, key, value)
    added = sync_photos(connection, photos_dir)
    if added:
        log.info("library synced: added %d photo metadata rows from %s", len(added), photos_dir)
    return connection


def list_photos(connection: sqlite3.Connection) -> list[PhotoItem]:
    """Return all photo metadata rows ordered by filename."""
    rows = connection.execute(
        "SELECT id, filename, visible, favorite, display_count, created_at, updated_at "
        "FROM photos ORDER BY filename"
    ).fetchall()
    return [_row_to_photo(row) for row in rows]


def pick_next_photo(
    connection: sqlite3.Connection,
    *,
    rng: random.Random | None = None,
    exclude_ids: Collection[int] = (),
) -> PhotoItem | None:
    """Pick a random visible photo with priority for the least-displayed ones.

    Only rows with visible = 1 are eligible. Among them, the minimum display_count
    is found and a random photo is chosen from those with that count, so every photo
    gets a fair turn (counts never drift more than one apart).
    """
    rows = connection.execute(
        "SELECT id, filename, visible, favorite, display_count, created_at, updated_at "
        "FROM photos WHERE visible = 1 ORDER BY filename"
    ).fetchall()
    excluded = set(exclude_ids)
    items = [_row_to_photo(row) for row in rows if int(row["id"]) not in excluded]
    if not items:
        return None
    least_shown = min(item.display_count for item in items)
    candidates = [item for item in items if item.display_count == least_shown]
    chooser = random.Random() if rng is None else rng
    return chooser.choice(candidates)


def increment_display_count(connection: sqlite3.Connection, photo_id: int) -> int:
    """Increment a photo's display_count and return the new value."""
    with connection:
        connection.execute(
            "UPDATE photos SET display_count = display_count + 1 WHERE id = ?", (photo_id,)
        )
    row = connection.execute(
        "SELECT display_count FROM photos WHERE id = ?", (photo_id,)
    ).fetchone()
    return int(row["display_count"]) if row is not None else 0
