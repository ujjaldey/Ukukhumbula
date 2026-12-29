"""SQLite photo library: schema, first-run seeding, metadata, settings and selection."""

from __future__ import annotations

import contextlib
import logging
import random
import sqlite3
from collections.abc import Collection
from dataclasses import dataclass
from pathlib import Path

from .photos import scan_photos
from .sleep_schedule import (
    DEFAULT_SLEEP_ENABLED,
    DEFAULT_SLEEP_END,
    DEFAULT_SLEEP_START,
    SleepSchedule,
)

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
DEFAULT_BANNER_SECONDS = 5.0
DEFAULT_SHOW_BANNER = True
# First-run seed value for settings.show_banner (banner enabled by default for 5 s).
SEED_SHOW_BANNER = True
SETTING_INTERVAL_MINUTES = "interval_minutes"
SETTING_BANNER_SECONDS = "banner_seconds"
SETTING_SHOW_BANNER = "show_banner"
SETTING_SLEEP_ENABLED = "sleep_enabled"
SETTING_SLEEP_START = "sleep_start"
SETTING_SLEEP_END = "sleep_end"
SETTING_PHOTO_HISTORY_LIMIT = "photo_history_limit"
SETTING_FAVORITES_ONLY_HOURS = "favorites_only_hours"
SETTING_SLIDESHOW_ORDER = "slideshow_order"
SEED_SLEEP_ENABLED = True
DEFAULT_PHOTO_HISTORY_LIMIT = 10
DEFAULT_FAVORITES_ONLY_HOURS = 6.0
DEFAULT_SLIDESHOW_ORDER = "fair"
SLIDESHOW_ORDERS = ("fair", "random", "sequential", "newest")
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


@dataclass(frozen=True)
class PhotoCounts:
    """Aggregate photo counts for status/UI (no full table load)."""

    total: int
    visible: int
    favorite: int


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


def get_favorites_only_hours(
    connection: sqlite3.Connection, default: float = DEFAULT_FAVORITES_ONLY_HOURS
) -> float:
    """Favorites-only duration in hours from DB settings (decimals supported)."""
    return _get_positive_float(connection, SETTING_FAVORITES_ONLY_HOURS, default)


def get_slideshow_order(
    connection: sqlite3.Connection, default: str = DEFAULT_SLIDESHOW_ORDER
) -> str:
    """Slideshow selection order from DB settings; invalid values use `default`."""
    raw = get_setting(connection, SETTING_SLIDESHOW_ORDER)
    if raw is None:
        return default
    value = raw.strip().lower()
    if value not in SLIDESHOW_ORDERS:
        log.warning(
            "invalid settings.%s value %r; expected one of %s, using %s",
            SETTING_SLIDESHOW_ORDER,
            raw,
            SLIDESHOW_ORDERS,
            default,
        )
        return default
    return value


def _get_bool(connection: sqlite3.Connection, key: str, default: bool) -> bool:
    raw = get_setting(connection, key)
    if raw is None:
        return default
    value = raw.strip().lower()
    if value in _TRUTHY:
        return True
    if value in _FALSY:
        return False
    log.warning("invalid settings.%s value %r; using %s", key, raw, default)
    return default


def get_show_banner(connection: sqlite3.Connection, default: bool = DEFAULT_SHOW_BANNER) -> bool:
    """Whether to show the startup banner (DB setting `show_banner`, boolean)."""
    return _get_bool(connection, SETTING_SHOW_BANNER, default)


def get_sleep_enabled(
    connection: sqlite3.Connection, default: bool = DEFAULT_SLEEP_ENABLED
) -> bool:
    """Whether the daily sleep window is enabled (DB setting `sleep_enabled`)."""
    return _get_bool(connection, SETTING_SLEEP_ENABLED, default)


def get_sleep_schedule(connection: sqlite3.Connection) -> SleepSchedule:
    """Daily local-time sleep schedule from DB settings (`sleep_enabled/start/end`)."""
    return SleepSchedule.from_settings(
        enabled=get_sleep_enabled(connection, DEFAULT_SLEEP_ENABLED),
        start_raw=get_setting(connection, SETTING_SLEEP_START),
        end_raw=get_setting(connection, SETTING_SLEEP_END),
    )


def get_photo_history_limit(
    connection: sqlite3.Connection, default: int = DEFAULT_PHOTO_HISTORY_LIMIT
) -> int:
    """Max length of the in-memory FIFO loaded-photo history (DB `photo_history_limit`)."""
    raw = get_setting(connection, SETTING_PHOTO_HISTORY_LIMIT)
    if raw is None:
        return default
    try:
        value = int(raw.strip())
    except ValueError:
        log.warning(
            "invalid settings.%s value %r; using %d",
            SETTING_PHOTO_HISTORY_LIMIT,
            raw,
            default,
        )
        return default
    if value < 0:
        log.warning(
            "settings.%s must be >= 0, got %r; using %d",
            SETTING_PHOTO_HISTORY_LIMIT,
            raw,
            default,
        )
        return default
    return value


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


def reset_photo_library(connection: sqlite3.Connection, photos_dir: str | Path) -> int:
    """Delete all photo files and photo metadata rows; keep settings intact."""
    directory = Path(photos_dir)
    removed = 0
    if directory.is_dir():
        for path in directory.iterdir():
            if not path.is_file():
                continue
            try:
                path.unlink()
                removed += 1
            except OSError as exc:
                log.warning("could not remove photo file %s: %s", path, exc)
    with connection:
        connection.execute("DELETE FROM photos")
        with contextlib.suppress(sqlite3.OperationalError):
            connection.execute("DELETE FROM sqlite_sequence WHERE name = 'photos'")
    return removed


def delete_photo(
    connection: sqlite3.Connection, photo_id: int, photos_dir: str | Path
) -> PhotoItem | None:
    """Physically delete one photo file and its DB row; return the deleted row or None.

    If the file cannot be removed, the DB row is left intact so the library stays
    consistent and the error propagates to the caller.
    """
    row = connection.execute(
        "SELECT id, filename, visible, favorite, display_count, created_at, updated_at "
        "FROM photos WHERE id = ?",
        (photo_id,),
    ).fetchone()
    if row is None:
        return None
    item = _row_to_photo(row)
    path = Path(photos_dir) / item.filename
    if path.is_file():
        path.unlink()
    with connection:
        connection.execute("DELETE FROM photos WHERE id = ?", (photo_id,))
    return item


def ensure_library(db_path: str | Path, photos_dir: str | Path) -> sqlite3.Connection:
    """Create DB + tables and an empty photos folder on first run; sync photo rows.

    A fresh installation has **no photos**: the SQLite `photos` table starts empty and
    the `photos/` directory is created empty (no sample images are generated). Every
    photo file the user later places in `photos_dir` gets a row with default metadata
    (visible=1, favorite=0, display_count=0); files missing from disk are removed from
    the table while existing metadata/settings are preserved. Default settings are
    inserted into `settings` (`interval_minutes = 1`, `banner_seconds = 5`,
    `show_banner` seeded true, sleep schedule
    `sleep_enabled = true`, `sleep_start = 01:00`, `sleep_end = 07:00`).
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
        SETTING_SLEEP_ENABLED: "1" if SEED_SLEEP_ENABLED else "0",
        SETTING_SLEEP_START: DEFAULT_SLEEP_START,
        SETTING_SLEEP_END: DEFAULT_SLEEP_END,
        SETTING_PHOTO_HISTORY_LIMIT: str(DEFAULT_PHOTO_HISTORY_LIMIT),
        SETTING_FAVORITES_ONLY_HOURS: str(DEFAULT_FAVORITES_ONLY_HOURS),
        SETTING_SLIDESHOW_ORDER: DEFAULT_SLIDESHOW_ORDER,
    }
    for key, value in defaults.items():
        if get_setting(connection, key) is None:
            set_setting(connection, key, value)
    added = sync_photos(connection, photos_dir)
    if added:
        log.info("library synced: added %d photo metadata rows from %s", len(added), photos_dir)
    return connection


def get_photo(connection: sqlite3.Connection, photo_id: int) -> PhotoItem | None:
    """Return one photo metadata row by DB id, or None if not found."""
    row = connection.execute(
        "SELECT id, filename, visible, favorite, display_count, created_at, updated_at "
        "FROM photos WHERE id = ?",
        (photo_id,),
    ).fetchone()
    return _row_to_photo(row) if row is not None else None


def list_photos(connection: sqlite3.Connection) -> list[PhotoItem]:
    """Return all photo metadata rows ordered by filename."""
    rows = connection.execute(
        "SELECT id, filename, visible, favorite, display_count, created_at, updated_at "
        "FROM photos ORDER BY filename"
    ).fetchall()
    return [_row_to_photo(row) for row in rows]


def count_photos(connection: sqlite3.Connection) -> PhotoCounts:
    """Return total/visible/favorite photo counts via SQL aggregates."""
    row = connection.execute(
        "SELECT COUNT(*) AS total, "
        "COALESCE(SUM(visible), 0) AS visible, "
        "COALESCE(SUM(favorite), 0) AS favorite FROM photos"
    ).fetchone()
    return PhotoCounts(
        total=int(row["total"]),
        visible=int(row["visible"]),
        favorite=int(row["favorite"]),
    )


def has_visible_favorite(connection: sqlite3.Connection) -> bool:
    """True if at least one visible favorite photo exists."""
    row = connection.execute(
        "SELECT 1 FROM photos WHERE visible = 1 AND favorite = 1 LIMIT 1"
    ).fetchone()
    return row is not None


def list_photos_page(
    connection: sqlite3.Connection,
    *,
    search: str = "",
    photo_filter: str = "all",
    page: int = 1,
    page_size: int = 60,
) -> tuple[list[PhotoItem], int, int]:
    """Return (items, clamped_page, total) for filtered/searched paginated photos.

    Filtering, search, ordering and LIMIT/OFFSET are done in SQL so large libraries
    don't need to be loaded into Python. `photo_filter` is `all`, `hidden` or `favorite`.
    Search matches filename substring (case-insensitive ASCII) or exact DB id.
    """
    clauses: list[str] = []
    params: list[object] = []
    if photo_filter == "hidden":
        clauses.append("visible = 0")
    elif photo_filter == "favorite":
        clauses.append("favorite = 1")
    needle = search.strip()
    if needle:
        clauses.append("(instr(lower(filename), lower(?)) > 0 OR CAST(id AS TEXT) = ?)")
        params.extend([needle, needle])
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    total = int(connection.execute(f"SELECT COUNT(*) FROM photos{where}", params).fetchone()[0])
    page_size = max(1, int(page_size))
    total_pages = max(1, (total + page_size - 1) // page_size)
    page = max(1, min(int(page), total_pages))
    offset = (page - 1) * page_size
    rows = connection.execute(
        "SELECT id, filename, visible, favorite, display_count, created_at, updated_at "
        f"FROM photos{where} ORDER BY filename LIMIT ? OFFSET ?",
        [*params, page_size, offset],
    ).fetchall()
    return [_row_to_photo(row) for row in rows], page, total


def pick_next_photo(
    connection: sqlite3.Connection,
    *,
    rng: random.Random | None = None,
    exclude_ids: Collection[int] = (),
    favorites_only: bool = False,
    order: str = DEFAULT_SLIDESHOW_ORDER,
    after_photo_id: int | None = None,
) -> PhotoItem | None:
    """Pick the next visible photo according to the configured slideshow order.

    Only rows with visible = 1 are eligible (and favorite = 1 when `favorites_only`
    is True). Orders: `fair` (random among least-shown, default), `random`,
    `sequential` (filename A-Z), `newest` (DB id descending). For sequential/newest,
    `after_photo_id` identifies the currently displayed photo so selection advances
    from it (wrapping around); without it the first item in that order is returned.
    """
    where = "visible = 1 AND favorite = 1" if favorites_only else "visible = 1"
    rows = connection.execute(
        "SELECT id, filename, visible, favorite, display_count, created_at, updated_at "
        f"FROM photos WHERE {where} ORDER BY filename"
    ).fetchall()
    excluded = set(exclude_ids)
    items = [_row_to_photo(row) for row in rows if int(row["id"]) not in excluded]
    if not items:
        return None
    chooser = random.Random() if rng is None else rng
    if order == "random":
        return chooser.choice(items)
    if order in ("sequential", "newest"):
        if order == "sequential":
            ordered = sorted(items, key=lambda item: (item.filename.casefold(), item.id))
        else:
            ordered = sorted(items, key=lambda item: item.id, reverse=True)
        if after_photo_id is not None:
            for index, item in enumerate(ordered):
                if item.id == after_photo_id:
                    return ordered[(index + 1) % len(ordered)]
        return ordered[0]
    least_shown = min(item.display_count for item in items)
    candidates = [item for item in items if item.display_count == least_shown]
    return chooser.choice(candidates)


class PhotoSelectionError(ValueError):
    """Requested photo id/filename was not found in the library."""


def resolve_photo(connection: sqlite3.Connection, selector: str) -> PhotoItem:
    """Resolve a DB photo id (digits) or filename (basename) to a `PhotoItem`."""
    value = selector.strip()
    if not value:
        raise PhotoSelectionError("photo selector must not be empty")
    row: sqlite3.Row | None = None
    if value.isdigit():
        row = connection.execute(
            "SELECT id, filename, visible, favorite, display_count, created_at, updated_at "
            "FROM photos WHERE id = ?",
            (int(value),),
        ).fetchone()
    if row is None:
        name = Path(value).name
        row = connection.execute(
            "SELECT id, filename, visible, favorite, display_count, created_at, updated_at "
            "FROM photos WHERE filename = ?",
            (name,),
        ).fetchone()
    if row is None:
        raise PhotoSelectionError(f"photo not found by id or filename: {selector!r}")
    return _row_to_photo(row)


def register_photo(connection: sqlite3.Connection, filename: str) -> bool:
    """Insert a default metadata row for `filename` if missing; return True if added.

    Existing metadata (visible, favorite, display_count) is preserved when the row
    already exists (e.g. an overwritten upload).
    """
    with connection:
        cursor = connection.execute(
            "INSERT OR IGNORE INTO photos (filename) VALUES (?)", (filename,)
        )
    return cursor.rowcount > 0


def update_photo_metadata(
    connection: sqlite3.Connection,
    photo_id: int,
    *,
    visible: bool | None = None,
    favorite: bool | None = None,
) -> PhotoItem | None:
    """Update visible/favorite flags for `photo_id`; return the updated item or None."""
    assignments: list[str] = []
    params: list[object] = []
    if visible is not None:
        assignments.append("visible = ?")
        params.append(int(bool(visible)))
    if favorite is not None:
        assignments.append("favorite = ?")
        params.append(int(bool(favorite)))
    if assignments:
        params.append(photo_id)
        with connection:
            connection.execute(f"UPDATE photos SET {', '.join(assignments)} WHERE id = ?", params)
    row = connection.execute(
        "SELECT id, filename, visible, favorite, display_count, created_at, updated_at "
        "FROM photos WHERE id = ?",
        (photo_id,),
    ).fetchone()
    return _row_to_photo(row) if row is not None else None


def get_photo_id(connection: sqlite3.Connection, filename: str) -> int | None:
    """Return the DB id for `filename`, or None if no row exists."""
    row = connection.execute("SELECT id FROM photos WHERE filename = ?", (filename,)).fetchone()
    return int(row["id"]) if row is not None else None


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
