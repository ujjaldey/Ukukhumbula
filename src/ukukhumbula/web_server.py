"""Built-in web UI server: settings, slideshow controls and photo uploads.

Uses only the standard library HTTP server (no extra web framework dependency).
The same `PhotoUploader` service used by the CLI handles uploaded files, and
`SlideshowControl` connects the HTTP API to the running slideshow thread.
"""

from __future__ import annotations

import contextlib
import io
import json
import logging
import math
import re
import shutil
import sqlite3
import subprocess
import threading
import time
from collections import OrderedDict
from collections.abc import Sequence
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

from PIL import Image, ImageOps

from . import app_version
from .config import Config
from .epaper import (
    DEFAULT_BRIGHTNESS,
    DEFAULT_CONTRAST,
    DEFAULT_SATURATION,
    DEFAULT_SHARPNESS,
)
from .photo_history import PhotoHistory
from .photo_library import (
    SLIDESHOW_ORDERS,
    PhotoSelectionError,
    count_photos,
    delete_photo,
    ensure_library,
    get_banner_seconds,
    get_favorites_only_hours,
    get_interval_minutes,
    get_photo,
    get_photo_history_limit,
    get_show_banner,
    get_sleep_schedule,
    get_slideshow_order,
    has_visible_favorite,
    list_photos_page,
    open_library,
    reset_photo_library,
    resolve_photo,
    set_setting,
    update_photo_metadata,
)
from .sleep_schedule import SleepSchedule, is_valid_time_string
from .slideshow_control import SlideshowControl
from .uploader import (
    ImageAdjustments,
    ImageLoadError,
    ImageTooSmallError,
    PhotoUploader,
    UploadError,
    VerticalPhotoError,
)

log = logging.getLogger("ukukhumbula.web")

MAX_UPLOAD_BYTES = 64 * 1024 * 1024
WEB_UI_FILE = Path(__file__).with_name("web_ui.html")
FAVICON_FILE = Path(__file__).with_name("favicon.svg")
THUMBNAIL_SIZE = (160, 120)
DEFAULT_PHOTOS_PAGE_SIZE = 60
MAX_PHOTOS_PAGE_SIZE = 60
MAX_IMAGE_CACHE_ENTRIES = 128
_PHOTO_THUMBNAIL_RE = re.compile(r"^/api/photos/(\d+)/thumbnail$")
_PHOTO_PREVIEW_RE = re.compile(r"^/api/photos/(\d+)/preview$")
_PHOTO_ITEM_RE = re.compile(r"^/api/photos/(\d+)$")
_SETTING_KEYS = (
    "interval_minutes",
    "banner_seconds",
    "show_banner",
    "sleep_enabled",
    "sleep_start",
    "sleep_end",
    "photo_history_limit",
    "favorites_only_hours",
    "slideshow_order",
)


class WebServerError(RuntimeError):
    """Raised when the web UI server cannot be started."""


class SettingsService:
    """Read/validate/update the DB-backed user settings for the web UI."""

    def __init__(self, config: Config) -> None:
        self.config = config

    def current(self, connection: sqlite3.Connection | None = None) -> dict[str, Any]:
        owns_connection = connection is None
        if connection is None:
            connection = open_library(self.config.slideshow.db_path)
        try:
            schedule = get_sleep_schedule(connection)
            return {
                "interval_minutes": get_interval_minutes(connection),
                "banner_seconds": get_banner_seconds(connection),
                "show_banner": get_show_banner(connection),
                "sleep_enabled": schedule.enabled,
                "sleep_start": schedule.start.strftime("%H:%M"),
                "sleep_end": schedule.end.strftime("%H:%M"),
                "photo_history_limit": get_photo_history_limit(connection),
                "favorites_only_hours": get_favorites_only_hours(connection),
                "slideshow_order": get_slideshow_order(connection),
            }
        finally:
            if owns_connection:
                connection.close()

    @staticmethod
    def _parse_positive_float(key: str, value: object) -> float:
        if isinstance(value, bool) or not isinstance(value, (int, float, str)):
            raise ValueError(f"{key} must be a positive number")
        try:
            number = float(value)
        except ValueError as exc:
            raise ValueError(f"{key} must be a positive number") from exc
        if not math.isfinite(number) or number <= 0:
            raise ValueError(f"{key} must be a finite number > 0")
        return number

    @staticmethod
    def _parse_bool(key: str, value: object) -> bool:
        if isinstance(value, bool):
            return value
        if isinstance(value, (int, float)) and value in (0, 1):
            return bool(value)
        if isinstance(value, str):
            lowered = value.strip().lower()
            if lowered in ("1", "true", "yes", "on"):
                return True
            if lowered in ("0", "false", "no", "off"):
                return False
        raise ValueError(f"{key} must be a boolean (true/false)")

    @staticmethod
    def _parse_history_limit(value: object) -> int:
        if isinstance(value, bool):
            raise ValueError("photo_history_limit must be an integer >= 0")
        if isinstance(value, float) and not value.is_integer():
            raise ValueError("photo_history_limit must be an integer >= 0")
        try:
            number = int(str(value).strip()) if not isinstance(value, int) else value
        except ValueError as exc:
            raise ValueError("photo_history_limit must be an integer >= 0") from exc
        if number < 0:
            raise ValueError("photo_history_limit must be >= 0")
        return number

    def update(self, payload: dict[str, object]) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise ValueError("settings payload must be a JSON object")
        unknown = sorted(set(payload) - set(_SETTING_KEYS))
        if unknown:
            raise ValueError(f"unknown setting(s): {', '.join(unknown)}")
        parsed: dict[str, str] = {}
        for key, value in payload.items():
            if key in ("interval_minutes", "banner_seconds", "favorites_only_hours"):
                parsed[key] = str(self._parse_positive_float(key, value))
            elif key in ("show_banner", "sleep_enabled"):
                parsed[key] = "1" if self._parse_bool(key, value) else "0"
            elif key in ("sleep_start", "sleep_end"):
                if not isinstance(value, str) or not is_valid_time_string(value):
                    raise ValueError(f"{key} must be HH:MM (24h), got {value!r}")
                parsed[key] = value.strip()
            elif key == "photo_history_limit":
                parsed[key] = str(self._parse_history_limit(value))
            elif key == "slideshow_order":
                if not isinstance(value, str) or value.strip().lower() not in SLIDESHOW_ORDERS:
                    raise ValueError(
                        "slideshow_order must be one of " + ", ".join(SLIDESHOW_ORDERS)
                    )
                parsed[key] = value.strip().lower()
        connection = open_library(self.config.slideshow.db_path)
        try:
            for key, raw_value in parsed.items():
                set_setting(connection, key, raw_value)
        finally:
            connection.close()
        return self.current()


class WebServer:
    """Background threaded HTTP server exposing the web UI and JSON API."""

    def __init__(
        self,
        config: Config,
        control: SlideshowControl,
        history: PhotoHistory | None = None,
        *,
        restart_command: Sequence[str] = ("memorias3", "restart"),
    ) -> None:
        self.config = config
        self.control = control
        self.history = history if history is not None else PhotoHistory(0)
        self.restart_command = tuple(restart_command)
        self.settings = SettingsService(config)
        self._httpd: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self._started_at = time.monotonic()
        self._image_cache: OrderedDict[tuple[int, tuple[int, int], int, int], bytes] = OrderedDict()
        self._image_cache_lock = threading.Lock()

    @property
    def uptime_seconds(self) -> int:
        """Seconds since the application web server started."""
        return max(0, int(time.monotonic() - self._started_at))

    @property
    def version(self) -> str:
        """Installed application version (wheel metadata, fallback to package constant)."""
        return app_version()

    @property
    def port(self) -> int:
        if self._httpd is not None:
            return int(self._httpd.server_address[1])
        return self.config.web.port

    @property
    def url(self) -> str:
        return self.config.web.base_url(self.port)

    @property
    def running(self) -> bool:
        return self._httpd is not None

    def start(self) -> None:
        if self._httpd is not None:
            return
        ensure_library(self.config.slideshow.db_path, self.config.slideshow.photos_dir).close()
        bind = (self.config.web.host, self.config.web.port)
        try:
            httpd = _WebHTTPServer(bind, self)
        except OSError as exc:
            raise WebServerError(
                f"cannot start web UI on {bind[0]}:{bind[1]}: {exc}. "
                "Set another [web] host/port in config.ini."
            ) from exc
        self._httpd = httpd
        self._thread = threading.Thread(
            target=httpd.serve_forever, name="ukukhumbula-web", daemon=True
        )
        self._thread.start()
        log.info("web: UI listening on %s (bind %s:%d)", self.url, bind[0], self.port)

    def restart_available(self) -> bool:
        """True when the configured `memorias3 restart` command is on PATH."""
        return shutil.which(self.restart_command[0]) is not None

    def schedule_restart(self) -> None:
        """Run the service restart command shortly after the HTTP response is sent."""
        command = list(self.restart_command)

        def _run_restart() -> None:
            time.sleep(0.5)
            try:
                result = subprocess.run(
                    command,
                    capture_output=True,
                    text=True,
                    timeout=60,
                    check=False,
                )
                if result.returncode != 0:
                    detail = (result.stderr or result.stdout or "").strip()
                    log.warning(
                        "web: %s exited with status %d%s",
                        " ".join(command),
                        result.returncode,
                        f": {detail}" if detail else "",
                    )
            except Exception as exc:
                log.error("web: failed to run %s: %s", " ".join(command), exc)

        threading.Thread(target=_run_restart, name="memorias3-restart", daemon=True).start()

    def stop(self) -> None:
        httpd = self._httpd
        thread = self._thread
        self._httpd = None
        self._thread = None
        if httpd is None:
            return
        httpd.shutdown()
        httpd.server_close()
        if thread is not None:
            thread.join(timeout=5.0)
        with self._image_cache_lock:
            self._image_cache.clear()
        log.info("web: UI stopped")


class _WebHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address: tuple[str, int], app: WebServer) -> None:
        self.app = app
        super().__init__(address, WebRequestHandler)


class WebRequestHandler(BaseHTTPRequestHandler):
    """Route GET/POST requests for UI + API; JSON responses."""

    server_version = "UkukhumbulaWeb/0.1"

    @property
    def app(self) -> WebServer:
        return self.server.app  # type: ignore[attr-defined]

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        log.debug("web: %s - %s", self.address_string(), format % args)

    def do_GET(self) -> None:
        try:
            self._handle_get()
        except Exception as exc:  # keep the server alive on per-request errors
            log.exception("web: GET failed: %s", exc)
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)})

    def do_POST(self) -> None:
        try:
            self._handle_post()
        except ValueError as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
        except Exception as exc:
            log.exception("web: POST failed: %s", exc)
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)})

    def do_PATCH(self) -> None:
        try:
            self._handle_patch()
        except ValueError as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
        except Exception as exc:
            log.exception("web: PATCH failed: %s", exc)
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)})

    def do_DELETE(self) -> None:
        try:
            self._handle_delete()
        except ValueError as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
        except Exception as exc:
            log.exception("web: DELETE failed: %s", exc)
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)})

    def _handle_get(self) -> None:
        route = urlsplit(self.path).path
        if route in ("/", "/index.html"):
            self._send_html(WEB_UI_FILE.read_text(encoding="utf-8"))
        elif route == "/api/status":
            self._send_json(HTTPStatus.OK, self._status_payload())
        elif route == "/api/settings":
            self._send_json(HTTPStatus.OK, {"settings": self.app.settings.current()})
        elif route == "/api/photos":
            self._send_json(HTTPStatus.OK, self._photos_page_payload())
        elif (match := _PHOTO_ITEM_RE.match(route)) is not None:
            self._handle_get_photo(int(match.group(1)))
        elif (match := _PHOTO_THUMBNAIL_RE.match(route)) is not None:
            self._send_photo_image(int(match.group(1)), THUMBNAIL_SIZE)
        elif (match := _PHOTO_PREVIEW_RE.match(route)) is not None:
            self._send_photo_image(
                int(match.group(1)),
                (self.app.config.display.width, self.app.config.display.height),
            )
        elif route == "/favicon.svg":
            self._send_bytes(HTTPStatus.OK, FAVICON_FILE.read_bytes(), "image/svg+xml")
        elif route == "/favicon.ico":
            self._send_empty(HTTPStatus.NO_CONTENT)
        else:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": f"not found: {route}"})

    def _handle_post(self) -> None:
        route = urlsplit(self.path).path
        if route == "/api/settings":
            payload = self._read_json()
            try:
                updated = self.app.settings.update(payload)
            except ValueError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return
            self._send_json(HTTPStatus.OK, {"settings": updated})
        elif route == "/api/control":
            self._handle_control()
        elif route == "/api/restart":
            self._handle_restart()
        elif route == "/api/library/reset":
            self._handle_library_reset()
        elif route == "/api/upload":
            self._handle_upload()
        else:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": f"not found: {route}"})

    def _handle_restart(self) -> None:
        if not self.app.restart_available():
            self._send_json(
                HTTPStatus.SERVICE_UNAVAILABLE,
                {"error": "memorias3 command not found; run 'memorias3 restart' manually"},
            )
            return
        log.info(
            "web: application restart requested; running %s",
            " ".join(self.app.restart_command),
        )
        self._send_json(HTTPStatus.ACCEPTED, {"ok": True, "restarting": True})
        self.app.schedule_restart()

    def _reset_photo_library(self) -> tuple[int, int]:
        """Clear all photo files/DB rows and in-memory app caches; return (files, rows)."""
        config = self.app.config
        connection = open_library(config.slideshow.db_path)
        try:
            removed_rows = count_photos(connection).total
            removed_files = reset_photo_library(connection, config.slideshow.photos_dir)
        finally:
            connection.close()
        with self.app._image_cache_lock:
            self.app._image_cache.clear()
        self.app.history.clear()
        return removed_files, removed_rows

    def _handle_library_reset(self) -> None:
        """Delete all photos + DB photo rows (web fresh-start upload mode)."""
        removed_files, removed_rows = self._reset_photo_library()
        log.info(
            "web: reset photo library (removed %d file(s), %d row(s))",
            removed_files,
            removed_rows,
        )
        self._send_json(
            HTTPStatus.OK,
            {"ok": True, "removed_files": removed_files, "removed_rows": removed_rows},
        )

    def _handle_get_photo(self, photo_id: int) -> None:
        connection = open_library(self.app.config.slideshow.db_path)
        try:
            item = get_photo(connection, photo_id)
        finally:
            connection.close()
        if item is None:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": f"photo not found: {photo_id}"})
            return
        self._send_json(HTTPStatus.OK, {"photo": self._photo_dict(item)})

    def _handle_delete(self) -> None:
        route = urlsplit(self.path).path
        match = _PHOTO_ITEM_RE.match(route)
        if match is None:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": f"not found: {route}"})
            return
        photo_id = int(match.group(1))
        connection = open_library(self.app.config.slideshow.db_path)
        try:
            deleted = delete_photo(connection, photo_id, self.app.config.slideshow.photos_dir)
        finally:
            connection.close()
        if deleted is None:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": f"photo not found: {photo_id}"})
            return
        with self.app._image_cache_lock:
            stale = [key for key in self.app._image_cache if key[0] == photo_id]
            for key in stale:
                self.app._image_cache.pop(key, None)
        self.app.history.remove(photo_id)
        current_id = self.app.control.status().get("current_photo_id")
        if current_id is not None and int(current_id) == photo_id:
            self.app.control.set_current(None, None)
        log.info("web: deleted photo id=%d filename=%s", deleted.id, deleted.filename)
        self._send_json(
            HTTPStatus.OK,
            {
                "ok": True,
                "deleted": {"id": deleted.id, "filename": deleted.filename},
            },
        )

    def _handle_patch(self) -> None:
        route = urlsplit(self.path).path
        match = _PHOTO_ITEM_RE.match(route)
        if match is None:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": f"not found: {route}"})
            return
        photo_id = int(match.group(1))
        payload = self._read_json()
        unknown = sorted(set(payload) - {"visible", "favorite"})
        if unknown:
            raise ValueError(f"unknown photo field(s): {', '.join(unknown)}")
        if not payload:
            raise ValueError("visible or favorite is required")
        values: dict[str, bool] = {}
        for key in ("visible", "favorite"):
            if key in payload:
                values[key] = self._parse_bool(key, payload[key])
        connection = open_library(self.app.config.slideshow.db_path)
        try:
            updated = update_photo_metadata(connection, photo_id, **values)
        finally:
            connection.close()
        if updated is None:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": f"photo not found: {photo_id}"})
            return
        log.info(
            "web: updated photo id=%d visible=%s favorite=%s",
            updated.id,
            updated.visible,
            updated.favorite,
        )
        self._send_json(HTTPStatus.OK, {"photo": self._photo_dict(updated)})

    @staticmethod
    def _parse_bool(key: str, value: object) -> bool:
        if isinstance(value, bool):
            return value
        if isinstance(value, (int, float)) and value in (0, 1):
            return bool(value)
        if isinstance(value, str):
            lowered = value.strip().lower()
            if lowered in ("1", "true", "yes", "on"):
                return True
            if lowered in ("0", "false", "no", "off"):
                return False
        raise ValueError(f"{key} must be a boolean (true/false)")

    def _handle_control(self) -> None:
        payload = self._read_json()
        action = payload.get("action")
        if not isinstance(action, str):
            raise ValueError("action is required")
        control = self.app.control
        if action == "pause":
            control.pause()
        elif action == "resume":
            control.resume()
        elif action == "toggle_pause":
            control.toggle_pause()
        elif action == "next":
            control.request_next()
        elif action == "previous":
            control.request_previous()
        elif action == "show_history":
            raw_index = payload.get("index")
            if isinstance(raw_index, bool) or raw_index is None:
                raise ValueError("show_history requires index")
            try:
                history_index = int(raw_index)
            except (TypeError, ValueError) as exc:
                raise ValueError("index must be an integer") from exc
            if history_index < 0 or history_index >= len(self.app.history):
                raise ValueError(f"history index out of range: {history_index}")
            control.request_history_index(history_index)
        elif action == "favorites_only":
            connection = open_library(self.app.config.slideshow.db_path)
            try:
                has_favorite = has_visible_favorite(connection)
                hours = get_favorites_only_hours(connection)
            finally:
                connection.close()
            if not has_favorite:
                raise ValueError(
                    "no visible favorite photos; mark at least one photo as favorite first"
                )
            control.request_favorites_only(hours * 3600.0)
            log.info("web: favorites-only slideshow requested for %g hours", hours)
        elif action == "sleep_now":
            control.request_sleep_now()
        elif action == "wake_now":
            control.request_wake_now()
        elif action == "show_now":
            raw_id = payload.get("photo_id")
            if isinstance(raw_id, bool) or raw_id is None:
                raise ValueError("show_now requires photo_id")
            try:
                photo_id = int(raw_id)
            except (TypeError, ValueError) as exc:
                raise ValueError("photo_id must be an integer") from exc
            connection = open_library(self.app.config.slideshow.db_path)
            try:
                resolve_photo(connection, str(photo_id))
            except PhotoSelectionError as exc:
                raise ValueError(f"photo not found: {photo_id}") from exc
            finally:
                connection.close()
            control.request_show_photo(photo_id)
        else:
            raise ValueError(f"unknown control action: {action!r}")
        self._send_json(
            HTTPStatus.OK,
            {"ok": True, "action": action, "slideshow": control.status()},
        )

    def _handle_upload(self) -> None:
        parsed = urlsplit(self.path)
        query = parse_qs(parsed.query)
        filename = (query.get("filename") or [""])[0].strip()
        if not filename:
            raise ValueError("filename query parameter is required")
        adjustments = ImageAdjustments(
            brightness=self._query_float(query, "brightness", DEFAULT_BRIGHTNESS),
            contrast=self._query_float(query, "contrast", DEFAULT_CONTRAST),
            sharpness=self._query_float(query, "sharpness", DEFAULT_SHARPNESS),
            saturation=self._query_float(query, "saturation", DEFAULT_SATURATION),
        )
        try:
            adjustments.validate()
        except ValueError as exc:
            raise ValueError(f"invalid image adjustment: {exc}") from exc
        overwrite = self._query_bool(query, "overwrite", False)
        fresh = self._query_bool(query, "fresh", False)
        length_header = self.headers.get("Content-Length")
        if length_header is None:
            raise ValueError("Content-Length header is required")
        try:
            length = int(length_header)
        except ValueError as exc:
            raise ValueError("invalid Content-Length") from exc
        if length <= 0:
            raise ValueError("empty upload body")
        if length > MAX_UPLOAD_BYTES:
            self._send_json(
                HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                {"error": f"file too large (max {MAX_UPLOAD_BYTES // (1024 * 1024)} MB)"},
            )
            return
        data = self.rfile.read(length)
        if fresh:
            removed_files, removed_rows = self._reset_photo_library()
            log.info(
                "web: fresh upload reset (removed %d file(s), %d row(s))",
                removed_files,
                removed_rows,
            )
        uploader = PhotoUploader.from_config(
            self.app.config,
            adjustments=adjustments,
            overwrite=overwrite,
            isolate_files=True,
        )
        try:
            photo = uploader.upload_bytes(data, filename)
        except (VerticalPhotoError, ImageTooSmallError) as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc), "skipped": True})
            return
        except (ImageLoadError, UploadError) as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            return
        log.info("web: uploaded %s -> id=%d %s", filename, photo.photo_id, photo.filename)
        self._send_json(
            HTTPStatus.CREATED,
            {
                "photo": {
                    "id": photo.photo_id,
                    "filename": photo.filename,
                    "source": photo.source,
                    "row_inserted": photo.row_inserted,
                    "thumbnail_url": f"/api/photos/{photo.photo_id}/thumbnail",
                    "preview_url": f"/api/photos/{photo.photo_id}/preview",
                }
            },
        )

    @staticmethod
    def _query_float(query: dict[str, list[str]], key: str, default: float) -> float:
        raw = (query.get(key) or [""])[0].strip()
        if not raw:
            return default
        try:
            value = float(raw)
        except ValueError as exc:
            raise ValueError(f"{key} must be a number") from exc
        if not math.isfinite(value):
            raise ValueError(f"{key} must be finite")
        return value

    @staticmethod
    def _query_bool(query: dict[str, list[str]], key: str, default: bool) -> bool:
        raw = (query.get(key) or [""])[0].strip().lower()
        if not raw:
            return default
        if raw in ("1", "true", "yes", "on"):
            return True
        if raw in ("0", "false", "no", "off"):
            return False
        raise ValueError(f"{key} must be a boolean")

    def _read_json(self) -> dict[str, Any]:
        length_header = self.headers.get("Content-Length")
        try:
            length = int(length_header or "0")
        except ValueError as exc:
            raise ValueError("invalid Content-Length") from exc
        if length <= 0 or length > 1024 * 1024:
            raise ValueError("JSON body required (max 1 MB)")
        raw = self.rfile.read(length)
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("invalid JSON body") from exc
        if not isinstance(payload, dict):
            raise ValueError("JSON object required")
        return payload

    def _status_payload(self) -> dict[str, Any]:
        connection = open_library(self.app.config.slideshow.db_path)
        try:
            settings = self.app.settings.current(connection)
            counts = count_photos(connection)
        finally:
            connection.close()
        schedule = SleepSchedule.from_settings(
            bool(settings["sleep_enabled"]),
            str(settings["sleep_start"]),
            str(settings["sleep_end"]),
        )
        return {
            "display": {
                "driver": self.app.config.display.driver,
                "width": self.app.config.display.width,
                "height": self.app.config.display.height,
                "color_mode": self.app.config.display.color_mode,
            },
            "photos_dir": self.app.config.slideshow.photos_dir,
            "web": {"url": self.app.url},
            "version": self.app.version,
            "uptime_seconds": self.app.uptime_seconds,
            "slideshow": self.app.control.status(),
            "sleep": {
                "enabled": schedule.enabled,
                "start": schedule.start.strftime("%H:%M"),
                "end": schedule.end.strftime("%H:%M"),
                "active_now": self.app.control.status().get("mode") == "sleep",
            },
            "settings": settings,
            "photos_count": counts.total,
            "visible_count": counts.visible,
            "favorite_count": counts.favorite,
            "history_index": self.app.history.current_index(),
            "history": self._history_payload(),
        }

    def _history_payload(self) -> list[dict[str, Any]]:
        entries = list(reversed(self.app.history.entries()))
        current_index = self.app.history.current_index()
        current_newest_index = None if current_index is None else len(entries) - 1 - current_index
        return [
            {
                "id": entry.photo_id,
                "filename": entry.filename,
                "thumbnail_url": f"/api/photos/{entry.photo_id}/thumbnail",
                "latest": index == 0,
                "current": index == current_newest_index,
            }
            for index, entry in enumerate(entries)
        ]

    @staticmethod
    def _photo_dict(item: Any) -> dict[str, Any]:
        return {
            "id": item.id,
            "filename": item.filename,
            "visible": item.visible,
            "favorite": item.favorite,
            "display_count": item.display_count,
            "created_at": item.created_at,
            "updated_at": item.updated_at,
            "thumbnail_url": f"/api/photos/{item.id}/thumbnail",
        }

    def _photos_page_payload(self) -> dict[str, Any]:
        parsed = urlsplit(self.path)
        query = parse_qs(parsed.query)
        search = (query.get("search") or [""])[0].strip()
        photo_filter = (query.get("filter") or ["all"])[0].strip().lower()
        if photo_filter in ("favorite", "favorites", "fav", "favs"):
            photo_filter = "favorite"
        elif photo_filter not in ("all", "hidden"):
            photo_filter = "all"
        try:
            page = max(1, int((query.get("page") or ["1"])[0]))
        except ValueError:
            page = 1
        try:
            page_size = int((query.get("page_size") or [str(DEFAULT_PHOTOS_PAGE_SIZE)])[0])
        except ValueError:
            page_size = DEFAULT_PHOTOS_PAGE_SIZE
        page_size = max(1, min(MAX_PHOTOS_PAGE_SIZE, page_size))
        connection = open_library(self.app.config.slideshow.db_path)
        try:
            items, page, total = list_photos_page(
                connection,
                search=search,
                photo_filter=photo_filter,
                page=page,
                page_size=page_size,
            )
        finally:
            connection.close()
        total_pages = max(1, math.ceil(total / page_size))
        return {
            "photos": [self._photo_dict(item) for item in items],
            "page": page,
            "page_size": page_size,
            "total": total,
            "total_pages": total_pages,
            "query": search,
            "filter": photo_filter,
        }

    def _send_photo_image(self, photo_id: int, max_size: tuple[int, int]) -> None:
        connection = open_library(self.app.config.slideshow.db_path)
        try:
            item = resolve_photo(connection, str(photo_id))
        except Exception:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": f"photo not found: {photo_id}"})
            return
        finally:
            connection.close()
        path = Path(self.app.config.slideshow.photos_dir) / item.filename
        if not path.is_file():
            self._send_json(HTTPStatus.NOT_FOUND, {"error": f"photo file missing: {item.filename}"})
            return
        try:
            stat = path.stat()
            key = (photo_id, max_size, stat.st_mtime_ns, stat.st_size)
            etag = f'"{photo_id}-{max_size[0]}x{max_size[1]}-{stat.st_mtime_ns}-{stat.st_size}"'
            if self.headers.get("If-None-Match") == etag:
                self.send_response(HTTPStatus.NOT_MODIFIED)
                self.send_header("ETag", etag)
                self.send_header("Cache-Control", "private, no-cache")
                self.end_headers()
                return
            with self.app._image_cache_lock:
                body = self.app._image_cache.get(key)
                if body is not None:
                    self.app._image_cache.move_to_end(key)
            if body is None:
                with Image.open(path) as source:
                    image = ImageOps.exif_transpose(source).convert("RGB")
                image.thumbnail(max_size)
                buffer = io.BytesIO()
                image.save(buffer, format="JPEG", quality=85)
                body = buffer.getvalue()
                with self.app._image_cache_lock:
                    self.app._image_cache[key] = body
                    self.app._image_cache.move_to_end(key)
                    while len(self.app._image_cache) > MAX_IMAGE_CACHE_ENTRIES:
                        self.app._image_cache.popitem(last=False)
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "private, no-cache")
            self.send_header("ETag", etag)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self._write_body(body)
        except Exception as exc:
            log.warning("web: image preview failed for %s: %s", path, exc)
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "image unavailable"})

    def _write_body(self, body: bytes) -> None:
        # Browser cancelled/closed the request (e.g. cancelled an upload).
        with contextlib.suppress(BrokenPipeError, ConnectionResetError):
            self.wfile.write(body)

    def _send_html(self, html: str) -> None:
        body = html.encode("utf-8")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self._write_body(body)

    def _send_bytes(self, status: HTTPStatus, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self._write_body(body)

    def _send_json(self, status: HTTPStatus, payload: dict[str, Any]) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self._write_body(body)

    def _send_empty(self, status: HTTPStatus) -> None:
        self.send_response(status)
        self.send_header("Content-Length", "0")
        self.end_headers()
