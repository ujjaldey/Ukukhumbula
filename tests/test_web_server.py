"""Integration tests for the built-in web UI/API server."""

from __future__ import annotations

import http.client
import io
import json
from pathlib import Path
from typing import Any

import pytest
from PIL import Image

from ukukhumbula.config import Config, DisplayConfig, SlideshowConfig, WebConfig
from ukukhumbula.photo_library import list_photos, open_library
from ukukhumbula.slideshow_control import SlideshowControl
from ukukhumbula.web_server import WebServer, WebServerError


def _make_config(tmp_path: Path) -> Config:
    return Config(
        display=DisplayConfig(width=40, height=30, color_mode="color"),
        slideshow=SlideshowConfig(
            photos_dir=str(tmp_path / "photos"),
            db_path=str(tmp_path / "data" / "lib.db"),
        ),
        web=WebConfig(host="127.0.0.1", port=0, hostname="frame.local"),
    )


@pytest.fixture
def web(tmp_path: Path):
    config = _make_config(tmp_path)
    control = SlideshowControl()
    server = WebServer(config, control)
    server.start()
    try:
        yield config, control, server
    finally:
        server.stop()


def _request(
    server: WebServer,
    method: str,
    path: str,
    body: bytes | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, bytes, dict[str, str]]:
    connection = http.client.HTTPConnection("127.0.0.1", server.port, timeout=10)
    try:
        connection.request(method, path, body=body, headers=headers or {})
        response = connection.getresponse()
        data = response.read()
        return response.status, data, dict(response.getheaders())
    finally:
        connection.close()


def _json(server: WebServer, method: str, path: str, payload: Any = None):
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json"} if body is not None else {}
    status, data, _ = _request(server, method, path, body, headers)
    return status, json.loads(data.decode("utf-8"))


def _png_bytes(color: str = "red", size: tuple[int, int] = (80, 60)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, color).save(buffer, format="PNG")
    return buffer.getvalue()


def test_web_server_starts_on_ephemeral_port_and_serves_ui(web) -> None:
    config, control, server = web
    assert server.running
    assert server.port > 0
    assert server.url == f"http://frame.local:{server.port}/"

    status, data, headers = _request(server, "GET", "/")
    html = data.decode("utf-8")
    assert status == 200
    assert "text/html" in headers["Content-Type"]
    assert "Ukukhumbula" in html
    assert "Upload photos" in html
    assert "/api/upload" in html
    assert "Settings" in html
    assert "Slideshow controls" in html
    assert "Previous photo" in html
    assert "Sleep now" in html and "Wake up now" in html
    assert "btn-header-refresh" in html
    assert "refreshCurrentPage" in html
    assert "updateControlButtonStates" in html and "waitForStatus" in html
    assert "waitForPhotoUpdate" in html
    assert "display_count > previousCount" in html
    assert "display: inline-flex;" in html and "gap: .38rem;" in html
    assert "padding: .4375rem .65rem .40625rem;" in html
    assert (
        'favBtn.className = photo.favorite ? "btn btn-outline-warning" '
        ': "btn btn-success fw-semibold";'
    ) in html
    assert "List Photos" in html and "See Photos" not in html
    assert 'id="photos-filter"' in html
    assert 'class="btn-group photo-filter"' in html
    assert 'class="btn-check" name="photo-filter" id="filter-all" value="all"' in html
    assert 'class="btn-group photo-filter"' in html
    assert 'class="btn-check" name="photo-filter" id="filter-hidden" value="hidden"' in html
    assert 'class="btn-check" name="photo-filter" id="filter-favorite" value="favorite"' in html
    start = html.index('id="photos-filter"')
    end = html.index("</div>", start)
    assert "btn-outline-secondary" in html[start:end]
    assert "btn-outline-primary" not in html[start:end]
    assert "All Photos" not in html and "Hidden Photos" not in html
    assert "filter: state.photos.filter" in html
    assert '<link rel="icon" type="image/svg+xml" href="/favicon.svg">' in html
    assert "<title>Memorias3</title>" in html
    assert "Ukukhumbula — Photo Frame" not in html
    assert "refreshPhotoLive" in html
    assert "showHistoryEntry" not in html
    assert "openHistoryPhotoModal" in html
    assert 'card.addEventListener("click", () => openHistoryPhotoModal(entry))' in html
    assert "modal-display-count" in html
    assert 'state.activeSection === "photos") refreshPhotoLive()' in html
    assert 'photo-modal").addEventListener("shown.bs.modal", () => { refreshStatus(); })' in html
    assert 'refreshStatus();\n    if (state.activeSection === "photos") refreshPhotoLive();' in html
    assert 'id="btn-favorites-only"' in html
    assert 'id="set-favorites-hours" name="favorites_only_hours"' in html
    assert 'id="set-order" name="slideshow_order"' in html
    assert "Slideshow order" in html and "Fair random (least shown)" in html
    assert "Favorites-only duration" in html
    assert "Slideshow &amp; history" not in html
    assert "Favorites only (6h)" not in html
    assert "Show only favorite photos for the next 6 hours" not in html
    assert "Favorites only</button>" in html
    assert "favoritesOnlyHoursSetting" in html
    assert "next_change_in_seconds" in html
    assert "updateSlideshowStatusDisplay" in html
    assert "formatCountdownDuration" in html
    assert "formatSlideshowCountdown" not in html
    assert '" · next in "' in html
    assert "nextChangeRemaining" in html
    assert "state.slideshowPhase" in html
    assert "slideshowPaused" in html
    assert 'text === "Displaying" || text === "Sleeping"' in html
    assert 'if (slide.paused && slide.phase !== "terminating") statusText = "Displaying";' in html
    assert "markOffline" in html and "Offline" in html
    assert "Disconnected" not in html
    assert "Initiating" in html and "Loading" in html and "Displaying" in html
    assert "Terminating" in html
    assert "setInterval(updateSlideshowStatusDisplay, 1000);" in html
    assert "}, 3000);" in html
    assert '"favorites_only": slideshow' in html or '"btn-favorites-only": slideshow' in html
    assert 'id="btn-restart-app"' in html
    assert 'id="restart-modal"' in html
    assert 'id="btn-confirm-restart"' in html
    assert html.index('id="btn-confirm-restart"') < html.index('data-bs-dismiss="modal">Cancel')
    assert "Restart Memorias3?" in html
    assert "window.confirm(" not in html
    assert "border-radius: var(--ukk-radius); font-weight: 600;" in html
    assert "--ukk-radius: .5rem;" in html
    assert "rounded-pill" not in html
    assert 'String(display.driver || "").toUpperCase()' in html
    assert ".badge { max-width: 100%; border-radius: var(--ukk-radius); }" in html
    assert "border-radius: 999px" not in html
    assert 'class="navbar-nav ms-lg-4 me-lg-auto' in html
    assert 'class="nav-status-meta' in html
    assert 'class="nav-status-actions' in html
    assert ".navbar .nav-status-actions { margin-left: auto; }" in html
    assert '"/api/restart"' in html
    assert 'id="brand-home"' in html
    assert "hashchange" in html
    assert "--panel-ratio" in html and "aspect-ratio" in html
    # Help texts and the per-page selector were removed in favor of pagination.
    assert "How the controls work" not in html
    assert "Recent photos loaded in memory" not in html
    assert "saved to <code>photos/</code>" not in html
    assert "Saved in SQLite" not in html
    assert "photos-page-size" not in html
    assert "12 / page" not in html and "60 / page" not in html
    assert "photos-pagination" in html
    assert "grid-template-columns: repeat(3, minmax(0, 1fr))" in html
    assert "@media (min-width: 576px) { .photo-grid { grid-template-columns: repeat(4" in html
    assert "@media (min-width: 992px) { .photo-grid { grid-template-columns: repeat(6" in html
    assert "pageSize: 60" in html
    assert "const currentIndex = items.findIndex((entry) => entry.current === true)" in html
    assert ': "Disabled";' in html
    assert '" · Paused"' in html
    assert '" (Active)"' in html
    assert "upload-actions" in html and "overwrite-row" in html
    assert 'id="upload-output-dir"' in html
    assert 'id="dither"' not in html
    assert "upload-preview-fallback" in html
    assert "canPreviewInBrowser" in html
    assert '["jpg", "jpeg", "png", "webp", "gif", "bmp", "avif"].includes(ext)' in html
    assert 'img.alt = ""' in html
    assert 'id="brightness" min="0" max="2" step="0.01" value="1.1"' in html
    assert 'id="contrast" min="0" max="2" step="0.01" value="1.2"' in html
    assert 'id="sharpness" min="0" max="2" step="0.01" value="1.3"' in html
    assert 'id="saturation" min="0" max="2" step="0.01" value="1.3"' in html
    assert 'id="val-brightness">1.10<' in html
    assert 'id="val-contrast">1.20<' in html
    assert 'id="val-sharpness">1.30<' in html
    assert 'id="val-saturation">1.30<' in html
    assert 'id="btn-delete-photo"' in html
    assert 'id="delete-photo-modal"' in html and 'id="btn-confirm-delete-photo"' in html
    assert "This permanently deletes" in html and "cannot be undone" in html
    assert 'api("/api/photos/" + photo.id, { method: "DELETE" })' in html
    assert 'class="toast-container position-fixed end-0 p-3" style="top: 4rem;"' in html
    assert "bottom-0 end-0 p-3" not in html
    assert "TOAST_COLOR_CLASSES" in html
    assert 'success: "text-bg-success"' in html
    assert 'error: "text-bg-danger"' in html
    assert 'warning: "text-bg-warning"' in html
    assert 'info: "text-bg-info"' in html
    assert 'id="btn-cancel-upload"' in html and "Cancelling…" in html
    assert "AbortController" in html and "uploadCancelled" in html
    assert "Cancelled: " in html
    assert 'id="upload-mode-append"' in html and 'value="append"' in html
    assert 'id="upload-mode-overwrite"' in html and 'value="overwrite"' in html
    assert 'id="upload-mode-fresh"' in html and 'value="fresh"' in html
    assert 'id="upload-mode-append" value="append" checked' in html
    assert 'id="fresh-upload-modal"' in html and 'id="btn-confirm-fresh-upload"' in html
    assert "/api/library/reset" in html
    assert "uploadModeHints" in html and "askFreshUploadConfirm" in html
    assert "Finished: " in html and " uploaded, " in html and " skipped, " in html
    assert "Memorias3 (Ukukhumbula). All rights reserved. © Ujjal Dey." in html
    assert "footer-year" in html and "footer-version" in html
    assert "renderFooterVersion(status.version)" in html
    assert '" · Version " + version' in html
    assert "settings-grid" in html
    assert 'class="col-12 col-md-4"' in html
    assert "Slide interval (minutes)" not in html
    assert 'id="set-interval" name="interval_minutes"' in html
    assert '<span class="input-group-text">minutes</span>' in html
    assert "Banner duration (seconds)" not in html
    assert 'id="set-banner" name="banner_seconds"' in html
    assert '<span class="input-group-text">seconds</span>' in html
    assert '" visible · "' in html and '" favs · "' in html and '" total"' in html
    assert html.count('class="col-12 col-md-6 col-lg-4"') == 6
    for card in (
        "stat-current",
        "stat-slideshow",
        "stat-photos",
        "stat-uptime",
        "stat-display",
        "stat-sleep",
    ):
        assert f'id="{card}"' in html
    assert "stat-history" not in html
    assert (
        html.index('id="stat-current"')
        < html.index('id="stat-slideshow"')
        < html.index('id="stat-photos"')
        < html.index('id="stat-display"')
        < html.index('id="stat-sleep"')
        < html.index('id="stat-uptime"')
    )
    assert "function formatUptime" in html
    assert "Math.floor(secs / 31536000)" in html
    assert 'years + "y " + days + "d " + hours + "h " + mins + "m"' in html
    assert "formatUptime(status.uptime_seconds)" in html
    assert "min-height: 108px" in html
    assert "overflow: hidden; text-overflow: ellipsis; white-space: nowrap;" in html
    assert "function trimImageName" in html
    assert "trimImageName(slide.current_filename)" in html
    assert "trimImageName(entry.filename)" in html
    assert '"#" + photo.id + " · " + trimImageName(photo.filename)' in html
    assert 'metaRow(dl, "Filename", trimImageName(photo.filename))' in html
    assert "trimImageName(file.name)" in html
    assert 'const suffix = "..." + ext;' in html
    assert 'const suffix = "..." + ext;' in html
    assert 'class="current-photo-meta min-w-0"' in html
    assert ".stat-card .current-thumb-wrap { width: 92px; max-width: 92px; }" in html
    assert "padding: .45rem; height: 100%; min-height: 108px;" in html
    assert ".stat-card { padding: .4rem; }" in html
    assert 'auto: "Auto"' in html and 'bwr: "BWR"' in html
    assert 'sleep.start + " – " + sleep.end' in html
    assert "settings-toggle" in html
    assert html.count('class="settings-toggle"') == 2
    assert html.index('id="set-show-banner"') < html.index('id="set-banner"')
    assert html.index('id="set-sleep-enabled"') < html.index('id="set-sleep-start"')
    assert 'id="btn-wake-now" disabled' in html
    assert '"Changing photo";' in html and "Changing photo…" not in html
    assert 'const loading = !!slide && slide.phase === "loading";' in html
    assert "const blocked = busy || loading;" in html
    assert "btn.disabled = blocked ||" in html
    assert '"btn-prev": slideshow && hasHistory && !paused' in html
    assert '"btn-pause": slideshow' in html
    assert '"btn-next": slideshow && !paused' in html
    assert '"btn-sleep-now": slideshow' in html
    assert '"btn-wake-now": sleeping' in html
    assert '"btn-show-now": slideshow' in html
    assert "timeoutMs = 30000" in html
    assert "if (document.hidden || state.actionBusy) return;" in html
    # Standard refresh/reload buttons were removed; only the header Refresh remains.
    assert "btn-refresh-status" not in html
    assert "btn-photos-reload" not in html
    assert html.index("mode-badge") < html.index("btn-header-refresh")
    assert 'btn btn-warning fw-semibold" id="btn-pause"' in html
    assert "btn-outline-danger" in html
    assert "btn-outline-info" in html
    assert "modal-pills" in html
    assert "Banner" in html and "Sleeping" in html
    assert "photo-modal" in html
    assert 'id="stat-current-card" role="button" tabindex="0"' in html
    assert "async function openCurrentPhotoModal()" in html
    assert 'api("/api/photos/" + photoId)' in html
    assert "renderPhotoModal(data.photo, { currentOnly: true })" in html
    assert '"btn-show-now": slideshow && !state.modalCurrentOnly && !modalShowingCurrent' in html
    assert "modalCurrentOnly: false" in html
    assert "modalShowingCurrent" in html
    assert "state.modalPhotoId = photo.id" in html
    assert "renderPhotoModal(data.photo, { currentOnly: entry.current === true })" in html
    assert "bootstrap" in html.lower()
    assert "font-awesome" in html.lower()
    assert 'name="viewport"' in html
    assert "@media (max-width: 575.98px)" in html


def test_web_status_settings_and_photos_endpoints(web) -> None:
    config, control, server = web
    status, payload = _json(server, "GET", "/api/status")
    assert status == 200
    assert payload["version"] == server.version
    assert payload["display"]["driver"] == "epd7in3e"
    assert payload["display"]["width"] == 40
    assert payload["display"]["color_mode"] == "color"
    assert payload["slideshow"]["mode"] == "idle"
    assert payload["slideshow"]["paused"] is False
    assert payload["sleep"]["enabled"] is True
    assert payload["sleep"]["start"] == "01:00"
    assert payload["sleep"]["end"] == "07:00"
    assert payload["photos_count"] == 0
    assert payload["visible_count"] == 0
    assert payload["favorite_count"] == 0
    assert payload["web"]["url"] == server.url
    assert isinstance(payload["uptime_seconds"], int) and payload["uptime_seconds"] >= 0
    assert payload["uptime_seconds"] == server.uptime_seconds

    status, settings = _json(server, "GET", "/api/settings")
    assert status == 200
    assert settings["settings"] == {
        "interval_minutes": 1.0,
        "banner_seconds": 5.0,
        "show_banner": True,
        "sleep_enabled": True,
        "sleep_start": "01:00",
        "sleep_end": "07:00",
        "photo_history_limit": 10,
        "favorites_only_hours": 6.0,
        "slideshow_order": "fair",
    }
    assert payload["history"] == []
    status, photos = _json(server, "GET", "/api/photos")
    assert status == 200
    assert photos["photos"] == []
    assert photos["total"] == 0 and photos["page"] == 1
    assert photos["total_pages"] == 1 and photos["page_size"] == 60


def test_web_settings_update_validates_and_persists(web) -> None:
    config, control, server = web
    status, payload = _json(
        server,
        "POST",
        "/api/settings",
        {
            "interval_minutes": 5,
            "banner_seconds": 2.5,
            "show_banner": True,
            "sleep_enabled": False,
            "sleep_start": "23:30",
            "sleep_end": "06:15",
            "photo_history_limit": 25,
            "favorites_only_hours": 1.5,
            "slideshow_order": "sequential",
        },
    )
    assert status == 200
    assert payload["settings"]["interval_minutes"] == 5.0
    assert payload["settings"]["show_banner"] is True
    assert payload["settings"]["sleep_enabled"] is False
    assert payload["settings"]["sleep_start"] == "23:30"
    assert payload["settings"]["photo_history_limit"] == 25
    assert payload["settings"]["favorites_only_hours"] == 1.5
    assert payload["settings"]["slideshow_order"] == "sequential"
    connection = open_library(config.slideshow.db_path)
    try:
        row = connection.execute(
            "SELECT value FROM settings WHERE key = 'interval_minutes'"
        ).fetchone()
        assert row["value"] == "5.0"
    finally:
        connection.close()

    for bad in (
        {"interval_minutes": 0},
        {"banner_seconds": -1},
        {"sleep_start": "25:00"},
        {"sleep_end": "7:00"},
        {"photo_history_limit": -1},
        {"photo_history_limit": 1.5},
        {"favorites_only_hours": 0},
        {"favorites_only_hours": -1},
        {"slideshow_order": "alphabetical"},
        {"sleep_enabled": "maybe"},
        {"unknown_key": 1},
    ):
        status, error = _json(server, "POST", "/api/settings", bad)
        assert status == 400, bad
        assert "error" in error


def test_web_control_actions_update_controller(web) -> None:
    config, control, server = web
    status, payload = _json(server, "POST", "/api/control", {"action": "pause"})
    assert status == 200 and payload["slideshow"]["paused"] is True
    assert control.paused is True
    status, payload = _json(server, "POST", "/api/control", {"action": "resume"})
    assert status == 200 and payload["slideshow"]["paused"] is False
    status, payload = _json(server, "POST", "/api/control", {"action": "toggle_pause"})
    assert status == 200 and payload["slideshow"]["paused"] is True
    _json(server, "POST", "/api/control", {"action": "resume"})
    status, payload = _json(server, "POST", "/api/control", {"action": "next"})
    assert status == 200 and payload["action"] == "next"
    assert control.wait_interval(0.01, __import__("threading").Event()).value == "next"
    status, payload = _json(server, "POST", "/api/control", {"action": "previous"})
    assert status == 200 and payload["action"] == "previous"
    assert control.wait_interval(0.01, __import__("threading").Event()).value == "previous"
    status, payload = _json(server, "POST", "/api/control", {"action": "sleep_now"})
    assert status == 200 and payload["action"] == "sleep_now"
    assert control.take_sleep_now() is True
    status, payload = _json(server, "POST", "/api/control", {"action": "wake_now"})
    assert status == 200 and payload["action"] == "wake_now"
    assert control.take_wake_now() is True
    status, error = _json(server, "POST", "/api/control", {"action": "boom"})
    assert status == 400 and "unknown control action" in error["error"]


def test_web_restart_uses_memorias3_restart_command(web, monkeypatch) -> None:
    config, control, server = web
    import threading

    import ukukhumbula.web_server as ws

    monkeypatch.setattr(ws.shutil, "which", lambda name: "/usr/local/bin/memorias3")
    monkeypatch.setattr(ws.time, "sleep", lambda _: None)
    called = threading.Event()
    calls = []

    def fake_run(command, **kwargs):
        calls.append(list(command))
        called.set()
        return type("Result", (), {"returncode": 0, "stdout": "", "stderr": ""})()

    monkeypatch.setattr(ws.subprocess, "run", fake_run)
    status, payload = _json(server, "POST", "/api/restart")
    assert status == 202 and payload["restarting"] is True
    assert called.wait(2)
    assert calls == [["memorias3", "restart"]]


def test_web_restart_reports_missing_command(web, monkeypatch) -> None:
    config, control, server = web
    import ukukhumbula.web_server as ws

    monkeypatch.setattr(ws.shutil, "which", lambda name: None)
    status, payload = _json(server, "POST", "/api/restart")
    assert status == 503 and "memorias3 command not found" in payload["error"]


def test_web_favorites_only_action_requires_visible_favorite(web) -> None:
    config, control, server = web
    from ukukhumbula.uploader import PhotoUploader

    status, error = _json(server, "POST", "/api/control", {"action": "favorites_only"})
    assert status == 400 and "no visible favorite photos" in error["error"]

    PhotoUploader.from_config(config).upload_image(Image.new("RGB", (60, 40), "red"), "fav")
    _json(server, "PATCH", "/api/photos/1", {"favorite": True})
    _json(server, "POST", "/api/settings", {"favorites_only_hours": 1.5})
    status, payload = _json(server, "POST", "/api/control", {"action": "favorites_only"})
    assert status == 200 and payload["action"] == "favorites_only"
    assert control.favorites_only_active() is True
    status, status_payload = _json(server, "GET", "/api/status")
    assert status == 200
    assert status_payload["slideshow"]["favorites_only"] is True
    remaining = status_payload["slideshow"]["favorites_only_remaining_seconds"]
    assert 1.4 * 3600 < remaining <= 1.5 * 3600


def test_web_status_reports_sleep_active_when_in_sleep_mode(web) -> None:
    config, control, server = web
    control.set_mode("sleep")
    status, payload = _json(server, "GET", "/api/status")
    assert status == 200 and payload["sleep"]["active_now"] is True
    control.set_mode("slideshow")
    status, payload = _json(server, "GET", "/api/status")
    assert status == 200 and payload["sleep"]["active_now"] is False


def test_web_upload_converts_photo_and_inserts_db_row(web) -> None:
    config, control, server = web
    data = _png_bytes("red", (100, 50))
    status, response, _ = _request(
        server,
        "POST",
        "/api/upload?filename=web_photo.png&brightness=1.1&contrast=1.0&sharpness=1.0&saturation=1.0",
        data,
        {"Content-Type": "application/octet-stream"},
    )
    payload = json.loads(response.decode("utf-8"))
    assert status == 201, payload
    assert payload["photo"]["id"] == 1
    assert payload["photo"]["filename"] == "web_photo.jpg"
    assert payload["photo"]["thumbnail_url"] == "/api/photos/1/thumbnail"
    assert payload["photo"]["preview_url"] == "/api/photos/1/preview"
    out_path = Path(config.slideshow.photos_dir) / "web_photo.jpg"
    assert out_path.is_file()
    with Image.open(out_path) as image:
        assert image.format == "JPEG"
        assert image.mode == "RGB"
        assert image.size == (40, 30)
    connection = open_library(config.slideshow.db_path)
    try:
        items = list_photos(connection)
    finally:
        connection.close()
    assert [(item.id, item.filename) for item in items] == [(1, "web_photo.jpg")]

    status, error = _json(server, "GET", "/api/photos")
    assert status == 200 and error["photos"][0]["filename"] == "web_photo.jpg"
    assert error["photos"][0]["thumbnail_url"] == "/api/photos/1/thumbnail"


def test_web_upload_skips_vertical_and_rejects_bad_inputs(web) -> None:
    config, control, server = web
    status, data, _ = _request(
        server,
        "POST",
        "/api/upload?filename=vertical.png",
        _png_bytes("blue", (30, 90)),
        {"Content-Type": "application/octet-stream"},
    )
    payload = json.loads(data.decode())
    assert status == 400
    assert payload["skipped"] is True
    assert "vertical photo skipped" in payload["error"]
    assert not (Path(config.slideshow.photos_dir) / "vertical.jpg").exists()

    status, data, _ = _request(server, "POST", "/api/upload?filename=bad.png", b"not an image")
    assert status == 400 and "cannot decode" in json.loads(data.decode())["error"]

    status, data, _ = _request(server, "POST", "/api/upload", _png_bytes())
    assert status == 400 and "filename" in json.loads(data.decode())["error"]

    status, data, _ = _request(
        server,
        "POST",
        "/api/upload?filename=bad.png&brightness=nope",
        _png_bytes(),
    )
    assert status == 400 and "brightness" in json.loads(data.decode())["error"]

    status, data, _ = _request(
        server,
        "POST",
        "/api/upload?filename=small.png",
        _png_bytes("green", (20, 15)),
        {"Content-Type": "application/octet-stream"},
    )
    small = json.loads(data.decode())
    assert status == 400
    assert small["skipped"] is True
    assert "dimensions too small" in small["error"]


def test_web_reset_photo_library_clears_photos_and_rows(web) -> None:
    config, control, server = web
    from ukukhumbula.photo_library import get_setting, open_library, set_setting
    from ukukhumbula.uploader import PhotoUploader

    uploader = PhotoUploader.from_config(config)
    uploader.upload_image(Image.new("RGB", (60, 40), "red"), "one")
    uploader.upload_image(Image.new("RGB", (60, 40), "green"), "two")
    connection = open_library(config.slideshow.db_path)
    set_setting(connection, "interval_minutes", "4")
    connection.close()
    status, old_thumb, old_headers = _request(server, "GET", "/api/photos/1/thumbnail")
    assert status == 200 and old_headers["Cache-Control"] == "private, no-cache"
    old_etag = old_headers["ETag"]

    status, data, _ = _request(server, "POST", "/api/library/reset")
    payload = json.loads(data.decode("utf-8"))
    assert status == 200
    assert payload == {"ok": True, "removed_files": 2, "removed_rows": 2}
    assert list(Path(config.slideshow.photos_dir).iterdir()) == []
    connection = open_library(config.slideshow.db_path)
    try:
        assert list_photos(connection) == []
        assert get_setting(connection, "interval_minutes") == "4"
    finally:
        connection.close()
    # Fresh upload reuses photo id=1; revalidation must return the new image, not
    # a browser-cached thumbnail/preview from the old library. The web endpoint
    # supports the same fresh flag as the CLI script (isolated worker included).
    status, response, _ = _request(
        server,
        "POST",
        "/api/upload?filename=one.png&fresh=1",
        _png_bytes("blue", (60, 40)),
        {"Content-Type": "application/octet-stream"},
    )
    assert status == 201, response
    uploaded = json.loads(response.decode("utf-8"))
    assert uploaded["photo"]["id"] == 1
    assert uploaded["photo"]["filename"] == "one.jpg"
    status, new_thumb, new_headers = _request(
        server,
        "GET",
        "/api/photos/1/thumbnail",
        headers={"If-None-Match": old_etag},
    )
    assert status == 200
    assert new_headers["ETag"] != old_etag
    assert new_headers["Cache-Control"] == "private, no-cache"
    assert new_thumb != old_thumb
    with Image.open(io.BytesIO(new_thumb)) as thumb:
        r, g, b = thumb.convert("RGB").getpixel((10, 10))
    assert b > r and b > g
    status, status_payload = _json(server, "GET", "/api/status")
    assert status == 200
    assert status_payload["photos_dir"] == config.slideshow.photos_dir
    assert status_payload["photos_count"] == 1


def test_web_delete_photo_physically_removes_file_row_cache_and_history(web) -> None:
    config, control, server = web
    from ukukhumbula.photo_history import HistoryEntry, PhotoHistory
    from ukukhumbula.photo_library import list_photos, open_library
    from ukukhumbula.uploader import PhotoUploader

    uploader = PhotoUploader.from_config(config)
    first = uploader.upload_image(Image.new("RGB", (60, 40), "red"), "one")
    second = uploader.upload_image(Image.new("RGB", (60, 40), "blue"), "two")
    first_path = Path(config.slideshow.photos_dir) / first.filename
    second_path = Path(config.slideshow.photos_dir) / second.filename
    assert first_path.is_file() and second_path.is_file()

    status, _, _ = _request(server, "GET", f"/api/photos/{first.photo_id}/thumbnail")
    assert status == 200
    history = PhotoHistory(4)
    history.add(HistoryEntry(first.photo_id, first.filename, Image.new("RGB", (5, 5))))
    history.add(HistoryEntry(second.photo_id, second.filename, Image.new("RGB", (5, 5))))
    history.select_index(0)
    server.history = history
    control.set_current(first.photo_id, first.filename)

    status, data, _ = _request(server, "DELETE", f"/api/photos/{first.photo_id}")
    payload = json.loads(data.decode("utf-8"))
    assert status == 200
    assert payload == {
        "ok": True,
        "deleted": {"id": first.photo_id, "filename": first.filename},
    }
    assert not first_path.exists()
    assert second_path.is_file()
    connection = open_library(config.slideshow.db_path)
    try:
        rows = list_photos(connection)
    finally:
        connection.close()
    assert [row.id for row in rows] == [second.photo_id]
    status, error = _json(server, "GET", f"/api/photos/{first.photo_id}")
    assert status == 404 and "photo not found" in error["error"]
    status, _, _ = _request(server, "GET", f"/api/photos/{first.photo_id}/thumbnail")
    assert status == 404
    assert [entry.photo_id for entry in history.entries()] == [second.photo_id]
    assert history.current() is None
    assert control.status()["current_photo_id"] is None
    status, status_payload = _json(server, "GET", "/api/status")
    assert status == 200
    assert status_payload["photos_count"] == 1
    assert [item["id"] for item in status_payload["history"]] == [second.photo_id]
    status, error = _json(server, "DELETE", f"/api/photos/{first.photo_id}")
    assert status == 404 and "photo not found" in error["error"]


def test_web_not_found_and_method_routes(web) -> None:
    config, control, server = web
    status, payload = _json(server, "GET", "/nope")
    assert status == 404 and "not found" in payload["error"]
    status, payload = _json(server, "POST", "/nope", {})
    assert status == 404
    status, data, _ = _request(server, "GET", "/favicon.ico")
    assert status == 204 and data == b""

    status, data, headers = _request(server, "GET", "/favicon.svg")
    assert status == 200 and headers["Content-Type"] == "image/svg+xml"
    assert b"<svg" in data and b"#3b82f6" in data


def test_web_photos_pagination_search_and_thumbnails(web) -> None:
    config, control, server = web
    from ukukhumbula.uploader import PhotoUploader

    uploader = PhotoUploader.from_config(config)
    names = ["beach_1", "beach_2", "mountain", "garden", "forest"]
    for name in names:
        uploader.upload_image(Image.new("RGB", (60, 40), "green"), name)

    status, counts_payload = _json(server, "GET", "/api/status")
    assert status == 200
    assert counts_payload["photos_count"] == 5
    assert counts_payload["visible_count"] == 5
    assert counts_payload["favorite_count"] == 0

    status, payload = _json(server, "GET", "/api/photos?page=1&page_size=2")
    assert status == 200
    assert payload["total"] == 5 and payload["total_pages"] == 3
    assert payload["page"] == 1 and len(payload["photos"]) == 2
    assert all(p["thumbnail_url"].endswith("/thumbnail") for p in payload["photos"])

    status, payload = _json(server, "GET", "/api/photos?page=3&page_size=2")
    assert len(payload["photos"]) == 1

    status, payload = _json(server, "GET", "/api/photos?search=beach")
    assert payload["total"] == 2
    assert [p["filename"] for p in payload["photos"]] == ["beach_1.jpg", "beach_2.jpg"]

    status, payload = _json(server, "GET", "/api/photos/1")
    assert status == 200 and payload["photo"]["id"] == 1
    assert payload["photo"]["display_count"] == 0
    status, error = _json(server, "GET", "/api/photos/999")
    assert status == 404 and "photo not found" in error["error"]

    status, payload = _json(server, "GET", "/api/photos?search=3")
    assert payload["total"] == 1 and payload["photos"][0]["filename"] == "mountain.jpg"

    status, payload = _json(server, "GET", "/api/photos?page=99&page_size=2")
    assert payload["page"] == 3

    status, payload = _json(server, "GET", "/api/photos?page=1&page_size=999")
    assert payload["page_size"] == 60 and len(payload["photos"]) == 5

    status, data, headers = _request(server, "GET", "/api/photos/1/thumbnail")
    assert status == 200
    assert headers["Content-Type"] == "image/jpeg"
    assert headers["Cache-Control"] == "private, no-cache"
    etag = headers["ETag"]
    assert etag
    with Image.open(io.BytesIO(data)) as thumb:
        assert thumb.format == "JPEG"
        assert thumb.width <= 160 and thumb.height <= 120
    status, cached_data, _ = _request(
        server, "GET", "/api/photos/1/thumbnail", headers={"If-None-Match": etag}
    )
    assert status == 304 and cached_data == b""

    status, payload = _json(server, "GET", "/api/photos/999/thumbnail")
    assert status == 404

    # Filters: all / hidden / favorite (combined with search/page).
    _json(server, "PATCH", "/api/photos/1", {"visible": False, "favorite": True})
    _json(server, "PATCH", "/api/photos/2", {"favorite": True})
    status, payload = _json(server, "GET", "/api/photos?filter=all")
    assert status == 200 and payload["total"] == 5 and payload["filter"] == "all"
    status, payload = _json(server, "GET", "/api/photos?filter=hidden")
    assert status == 200 and payload["total"] == 1 and payload["filter"] == "hidden"
    assert [p["filename"] for p in payload["photos"]] == ["beach_1.jpg"]
    status, payload = _json(server, "GET", "/api/photos?filter=favorite")
    assert status == 200 and payload["total"] == 2 and payload["filter"] == "favorite"
    assert [p["filename"] for p in payload["photos"]] == ["beach_1.jpg", "beach_2.jpg"]
    status, payload = _json(server, "GET", "/api/photos?filter=hidden&search=beach")
    assert payload["total"] == 1
    status, payload = _json(server, "GET", "/api/photos?filter=unknown")
    assert payload["filter"] == "all" and payload["total"] == 5
    status, counts_payload = _json(server, "GET", "/api/status")
    assert counts_payload["photos_count"] == 5
    assert counts_payload["visible_count"] == 4
    assert counts_payload["favorite_count"] == 2


def test_web_photo_metadata_patch_and_preview(web) -> None:
    config, control, server = web
    from ukukhumbula.uploader import PhotoUploader

    PhotoUploader.from_config(config).upload_image(Image.new("RGB", (60, 40), "orange"), "editable")
    status, payload = _json(server, "PATCH", "/api/photos/1", {"favorite": True, "visible": False})
    assert status == 200
    photo = payload["photo"]
    assert photo["id"] == 1
    assert photo["favorite"] is True and photo["visible"] is False
    connection = open_library(config.slideshow.db_path)
    try:
        row = list_photos(connection)[0]
    finally:
        connection.close()
    assert row.favorite is True and row.visible is False

    status, data, headers = _request(server, "GET", "/api/photos/1/preview")
    assert status == 200 and headers["Content-Type"] == "image/jpeg"
    with Image.open(io.BytesIO(data)) as preview:
        assert preview.format == "JPEG" and preview.width <= 40 and preview.height <= 30

    status, payload = _json(server, "POST", "/api/control", {"action": "show_now", "photo_id": 1})
    assert status == 200 and payload["action"] == "show_now"
    assert control.consume_show_photo_request() == 1
    status, error = _json(server, "POST", "/api/control", {"action": "show_now", "photo_id": 999})
    assert status == 400 and "photo not found" in error["error"]
    status, error = _json(server, "POST", "/api/control", {"action": "show_now"})
    assert status == 400 and "photo_id" in error["error"]

    status, payload = _json(server, "PATCH", "/api/photos/1", {"favorite": False})
    assert status == 200 and payload["photo"]["favorite"] is False
    assert payload["photo"]["visible"] is False  # untouched field preserved

    status, error = _json(server, "PATCH", "/api/photos/1", {"visible": "maybe"})
    assert status == 400 and "visible" in error["error"]
    status, error = _json(server, "PATCH", "/api/photos/1", {"nope": True})
    assert status == 400 and "unknown photo field" in error["error"]
    status, error = _json(server, "PATCH", "/api/photos/999", {"favorite": True})
    assert status == 404


def test_web_status_includes_history(web) -> None:
    config, control, server = web
    from ukukhumbula.photo_history import HistoryEntry, PhotoHistory

    history = PhotoHistory(4)
    history.add(HistoryEntry(3, "first.png", Image.new("RGB", (5, 5))))
    history.add(HistoryEntry(4, "second.png", Image.new("RGB", (5, 5))))
    history.add(HistoryEntry(4, "second.png", Image.new("RGB", (5, 5))))
    server.history = history
    control.set_current(4, "second.png")
    status, payload = _json(server, "GET", "/api/status")
    assert status == 200
    assert [item["id"] for item in payload["history"]] == [4, 4, 3]
    assert payload["history"][0]["filename"] == "second.png"
    assert payload["history"][0]["latest"] is True
    assert payload["history"][1]["latest"] is False
    # Duplicate photo ids are highlighted only at the current history index.
    assert [item["current"] for item in payload["history"]] == [True, False, False]
    assert payload["history"][2]["thumbnail_url"] == "/api/photos/3/thumbnail"

    # After "previous" only the selected older entry is highlighted.
    history.select_previous()
    control.set_current(4, "second.png")
    status, payload = _json(server, "GET", "/api/status")
    assert status == 200
    assert [item["current"] for item in payload["history"]] == [False, True, False]
    history.select_previous()
    control.set_current(3, "first.png")
    status, payload = _json(server, "GET", "/api/status")
    assert status == 200
    assert [item["current"] for item in payload["history"]] == [False, False, True]
    assert payload["history_index"] == 0

    status, payload = _json(server, "POST", "/api/control", {"action": "show_history", "index": 1})
    assert status == 200 and payload["action"] == "show_history"
    assert control.consume_history_index() == 1
    status, error = _json(server, "POST", "/api/control", {"action": "show_history", "index": 9})
    assert status == 400 and "history index out of range" in error["error"]
    status, error = _json(server, "POST", "/api/control", {"action": "show_history"})
    assert status == 400 and "index" in error["error"]


def test_web_server_double_start_and_port_conflict(tmp_path: Path) -> None:
    config = _make_config(tmp_path)
    first = WebServer(config, SlideshowControl())
    first.start()
    try:
        first.start()  # idempotent while running
        assert first.running
        bound_port = first.port
        conflicting = Config(
            display=config.display,
            slideshow=config.slideshow,
            web=WebConfig(host="127.0.0.1", port=bound_port),
        )
        with pytest.raises(WebServerError, match="cannot start web UI"):
            WebServer(conflicting, SlideshowControl()).start()
    finally:
        first.stop()
    assert first.running is False
    first.stop()  # idempotent
