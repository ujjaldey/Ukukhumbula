# Requirements — UKUKHUMBULA

_Last updated: 2026-12-26. This is a living document: update it whenever requirements
are added, changed, clarified, completed or ruled out._

**Status legend:** ✅ confirmed & implemented · 🚧 confirmed, not yet built ·
❓ open question / TBD

## 1. Product

| ID | Requirement | Status |
| --- | --- | --- |
| R-PROD-1 | UKUKHUMBULA is a personal, Python-based Raspberry Pi IoT application. | ✅ |
| R-PROD-2 | UKUKHUMBULA displays images on an e-ink display attached to the Raspberry Pi. | 🚧 Phase 1 in progress |
| R-PROD-3 | It is a personal project (no multi-user, commercial or scaling requirements stated). | ✅ |

## 2. Development workflow & environment

| ID | Requirement | Status |
| --- | --- | --- |
| R-DEV-1 | Code is written/edited on the user's MacBook; it is executed on the Raspberry Pi through a remote shell over SSH. | ✅ |
| R-DEV-2 | The project uses the user's GitHub repository `ujjaldey/Raspberry-PI-Remote-Development` as its remote-development base. | ✅ |
| R-DEV-3 | Pi connection details live only in git-ignored `deploy.conf` (template `deploy.conf.example`) and are never committed; real host/user/port/directory values are not recorded in tracked docs. Verified locally: Raspberry Pi on the same network, aarch64, Python 3.13.5, rsync present, passwordless key SSH works. | ✅ |
| R-DEV-4 | One command (`make run`) syncs the project to the Pi and runs it there, streaming output back to the laptop. | ✅ |
| R-DEV-5 | Tests and lint run locally on the Mac without needing the Pi (`make test`, `make lint`). | ✅ |
| R-DEV-6 | Maintain an OpenCode-readable guide (`AGENTS.md`) that agents read and refer to during development. | ✅ |
| R-DEV-7 | Maintain `requirements.md` capturing all requirements up to date. | ✅ |
| R-DEV-8 | Keep `AGENTS.md` and `requirements.md` updated as development progresses (every meaningful change). | ✅ (ongoing rule) |
| R-DEV-9 | Keep `README.md`, `DEVELOPMENT.md` and `llms.txt` consistent with actual commands and behaviour. **Always update the instructions in `README.md`** (end-user setup/run directly on the Raspberry Pi — e.g. `bash scripts/rpi/install-deps.sh`, `bash scripts/rpi/run.sh`, config, DB settings) **and `DEVELOPMENT.md`** (developer Mac + remote Pi over SSH workflow, `make` commands, tests/debugging) whenever setup, dependencies, install steps, commands, display hardware or configuration change. | ✅ (ongoing rule) |
| R-DEV-10 | The project has its own Git repository: `origin` = `git@github.com:ujjaldey/Ukukhumbula.git`; the original template remote is kept as `template`. | ✅ |
| R-DEV-11 | **Never commit anything unless the user explicitly asks — ask the user before every commit.** When asked to commit, commit locally (branch `develop`); push to `origin` only after finishing a feature/milestone or when explicitly asked. | ✅ (ongoing rule) |
| R-DEV-12 | Do not commit unwanted, generated or sensitive files/info to GitHub: no `deploy.conf`, `.env*`, SSH keys/tokens, `.venv/`, `.deps/`, `.idea/`, caches, `uv.lock`, logs, bytecode, or real IP/hostname/username/remote paths in tracked docs (use placeholders). Review staged files before every commit. | ✅ (ongoing rule) |
| R-DEV-13 | The user's IDE is **PyCharm**. No VS Code templates or `.vscode/` folders are generated or committed; IDE tooling stays IDE-agnostic (`make` + scripts) and `.idea/` stays local and git-ignored. | ✅ |

## 3. Phase 0 — Boilerplate + Hello World on the remote Pi

| ID | Requirement | Status |
| --- | --- | --- |
| R-P0-1 | Create minimal boilerplate code for UKUKHUMBULA (package, remote scripts, Makefile, tests, systemd template, docs). | ✅ |
| R-P0-2 | Print "Hello, World!" on the remote Raspberry Pi via SSH using the boilerplate (not on the laptop). | ✅ verified 2026-12-26 |
| R-P0-3 | The greeting line identifies where it ran (host / machine / Python / executable). | ✅ |
| R-P0-4 | Do not jump into e-ink application development yet; wait for the user's go-ahead. | ✅ (superseded — Phase 1 started 2026-12-26 at user's request) |

**Verification record (2026-12-26):** `make run` synced to `<RPI_DIR>` on the Pi and
logged (host/path redacted in this tracked doc):

```text
2026-12-26T10:00:00.000Z INFO     ukukhumbula [<pid>] app:run:29 - Hello, World!
2026-12-26T10:00:00.000Z INFO     ukukhumbula [<pid>] app:run:30 - from host=<pi-host> machine=aarch64 python=3.13.5 executable=<RPI_DIR>/.venv/bin/python
2026-12-26T10:00:00.000Z INFO     ukukhumbula [<pid>] app:run:31 - display=epd5in65f size=600x448
```

Local `make test` → 24 passed; `make lint` → all checks passed.

## 4. Logging (running log, 7-day retention)

| ID | Requirement | Status |
| --- | --- | --- |
| R-LOG-1 | Every application run logs to a running log file in addition to console output. Default: `logs/ukukhumbula.log` inside the project directory. | ✅ |
| R-LOG-2 | The running log rotates automatically (daily at local midnight to `ukukhumbula.log.YYYY-MM-DD`) and keeps only the last **7 days**; older rotated logs are deleted automatically (6 daily backups + startup pruning of rotated files older than 7 days). | ✅ verified 2026-12-26 |
| R-LOG-3 | Log location is configurable: `--log-file PATH`, `UKK_LOG_FILE=/path/file.log`, or `UKK_LOG_DIR=/path/dir`. | ✅ |
| R-LOG-4 | Logs are runtime artifacts: `logs/` is git-ignored, excluded from rsync, never committed to GitHub, and must not contain secrets. | ✅ (ongoing rule) |
| R-LOG-5 | Proper logging format: every line is `<ISO-8601 UTC timestamp with ms> <LEVEL:8> <logger> [<pid>] <module>:<function>:<line> - <message>` (e.g. `2026-12-26T10:00:00.000Z INFO     ukukhumbula [12345] app:run:27 - Hello, World!`). Console and file handlers share one formatter; setup happens once in the CLI; messages use lazy `%s` formatting. | ✅ verified 2026-12-26 |

Verification record: pytest covers console+file parity, the exact log-line format,
midnight rotation settings, 7-day pruning and handler replacement (part of the 24
tests); `make run` on the Pi logged the new format and wrote `logs/ukukhumbula.log`
on the Pi.

## 5. Code quality, organization & efficiency (24×7)

| ID | Requirement | Status |
| --- | --- | --- |
| R-CODE-1 | All development code follows Python best practices and PEP 8 coding style: `ruff` check + format enforced (line length 100, rules `E,F,I,UP,B,SIM`), type hints, docstrings, Python 3.9+ compatible, stdlib preferred. | ✅ (ongoing rule) |
| R-CODE-2 | DRY — do not repeat code: shared helpers, constants and test fixtures; no copy-pasted logic across modules/scripts/tests. | ✅ (ongoing rule) |
| R-CODE-3 | Properly organized and modularized: single-responsibility modules (`cli.py` = args/entry, `app.py` = core logic, `logging_setup.py` = logging, `__main__.py` = entry shim); new features get focused modules; tests mirror modules with shared fixtures in `tests/conftest.py`. | ✅ verified 2026-12-26 |
| R-CODE-4 | Efficient for 24×7 operation on a Raspberry Pi: low CPU and memory footprint — no busy-wait loops (wait on events/sleeps), bounded state (no unbounded lists/caches/histories), process one item at a time and release large objects, lazy imports for heavy/hardware libraries. | ✅ (ongoing rule) |
| R-CODE-5 | No memory leaks, handle leaks or overhead: close files/images/handlers/threads properly (context managers or explicit `close()`), replace/close logging handlers on reconfigure, handle SIGINT/SIGTERM cleanly, lazy `%s` log formatting, recover from per-cycle errors without crashing. | ✅ verified 2026-12-26 (handler-cleanup fixture + handler-replacement test) |
| R-CODE-6 | New feature modules use OOP Python: class-based components with dataclasses/enums and full type hints (e.g. `PhotoUploader`, `SourceImageLoader`, `DisplayImageConverter`, `ImageAdjustments`, `UploadReport` in `uploader.py`; `UploadCommand` CLI), reusable by CLI and future web uploader. | ✅ implemented 2026-12-26 |

## 6. Phase 1 — E-ink image display (in progress)

### 6.1 Confirmed display hardware & dependencies

Source: Waveshare wiki "5.65inch e-Paper Module (F) Manual" (retrieved 2026-12-26) and
the Waveshare `e-Paper` Python library (`RaspberryPi_JetsonNano/python`).

| ID | Requirement | Status |
| --- | --- | --- |
| R-EINK-1 | Display images on an e-ink display connected to the Raspberry Pi. | 🚧 Phase 1 in progress |
| R-EINK-2 | **Display panel:** Waveshare 5.65inch e-Paper Module (F) — 600×448 px, 7 colours (black, white, green, blue, red, yellow, orange), 2 grey levels, SPI interface, refresh time < 35 s, operating temperature 15–35 °C, power 3.3 V/5 V + GND. | ✅ hardware confirmed |
| R-EINK-3 | **Wiring / SPI:** HAT plugs onto the 40-pin header or via 8-pin cable: DIN=MOSI (pin 19), CLK=SCLK (pin 23), CS=CE0 (pin 24), DC=GPIO25 (pin 22), RST=GPIO17 (pin 11), BUSY=GPIO24 (pin 18), VCC=3.3 V/5 V, GND. SPI must be enabled (`sudo raspi-config` → Interface Options → SPI → Yes). | ✅ verified on Pi (`/dev/spidev0.0` present; user in `spi`/`gpio` groups; SPI opens) |
| R-EINK-4 | **Driver library:** Waveshare `waveshare_epd` Python library, module `epd5in65f` (class `EPD`, 600×448). Methods: `init()`, `Clear()`, `getbuffer(image)`, `display(buffer)`, `sleep()`, `reset()`. `getbuffer()` accepts a 600×448 RGB image (448×600 auto-rotates), quantizes to the 7-colour palette (black, white, green, blue, red, yellow, orange) and packs two 4-bit pixels per byte → 134,400-byte buffer. | ✅ verified on Pi (offline: white `0x11`, red `0x44`, black `0x00`, 134,400 bytes) |
| R-EINK-5 | **Dependency install script (clean, idempotent, python3 on Pi):** `make install-deps` → `scripts/rpi/install-deps.sh`. Ensures apt packages `python3-pil`, `python3-numpy`, `python3-spidev`, `python3-gpiozero` (plus `python3-pip`, `git` if missing), installs the Waveshare library pinned to commit `d28b3c4cfc78eef1c6cd6e6e3013654e449d2864` into project-local `.deps/` with `pip --target --no-deps --no-cache-dir` (no sudo, no system Python pollution), verifies SPI + imports + panel size. `.deps/` is git-ignored and excluded from rsync. `scripts/rpi/env.sh` adds `src/` and `.deps/` to `PYTHONPATH` for all Pi-side scripts. | ✅ verified 2026-12-26 on Pi (Pi 4 Model B Rev 1.4, Debian 13 trixie, Python 3.13.5; two clean runs) |
| R-EINK-6 | **Panel care (from manual):** put the panel to deep sleep after every refresh (`sleep()`); clear on first/wake refresh; wait/re-init after sleep before refreshing again; recommended refresh interval ≥ 180 s and refresh at least once every 24 h; never leave the panel powered in high-voltage state for long periods. | 🚧 guideline for implementation |
| R-EINK-7 | **7-colour rendering:** images prepared at 600×448 and mapped to the panel's 7-colour palette (Floyd–Steinberg dithering via Pillow/driver `getbuffer`); border colour comes from driver init (`0x3C`/`0x50`). | 🚧 to implement |
| R-EINK-8 | **Configurable display selection (any Waveshare e-Paper panel):** `config.ini` `[display]` holds `driver` (module name under `waveshare_epd`, default dev panel `epd7in3e`), `width`, `height`; `--config PATH` / `UKK_CONFIG` override the path. `config.py` loads/validates it, the app logs the selected display at startup, `make install-deps` reads it (skips the download if that driver is already in `.deps/`, otherwise fetches the pinned Waveshare library; verifies the `EPD` class and that `EPD_WIDTH`×`EPD_HEIGHT` match `width`×`height`), and `make doctor` validates the selected display + driver. After switching panels the user edits `config.ini` and re-runs `make install-deps` (re-running the installer is expected/okay). | ✅ verified 2026-12-26 |
| R-EINK-9 | **Banner screen on run:** on app start, if DB setting `show_banner` is true (first-run seed true), show a centred single-column banner for `banner_seconds` (DB `settings`, default 5, must be > 0) and then clean up; the slideshow starts only after the banner has finished. Order: (1) header **"Memorias 3"** at top — largest text, **Alkatra** variable font weight 700, capped to 82% panel width (~95 px at 600×448), with padding below the top stripe (centre at 25% panel height); (2) sample **QR code** centred and placed low (top at 50% panel height; QR code encodes the built-in web UI URL from `[web] hostname/port` (default auto `<system-hostname>.local` on port 80) so scanning opens the control page); (3) attribution lines near the bottom — **"Project Ukukhumbula"** Alkatra weight 500, no italic (~19 px) and **"Designed and Built by **Ujjal Dey**."** with Ujjal Dey weight 700, rest 500, smaller (~14 px, ~74% of line 1); (4) final small version line **"Version <version>"** below attribution; **no date/time**. 7-colour stripes top/bottom. **Single font only: `Alkatra.ttf` (+ `Alkatra-OFL.txt`)** under `assets/fonts/` — no other font families; Pi has no system fonts. | ✅ verified 2026-12-26 (banner ran on Pi exit 0); DB-driven duration/visibility implemented (202 local tests, final Pi run pending) |
| R-EINK-10 | **Display lifecycle & clean exit:** on start initialize/reset the panel and clear the screen before showing the banner; after the banner duration clear the screen to white and put the panel to deep sleep; on SIGINT/SIGTERM interrupt the wait immediately, **wake the panel, clear the screen and deep sleep**, log the interruption, exit cleanly code 0 (no traceback, no leftover process). Normal exits, timeouts and errors also clean up in `finally` with wake + clear + sleep; `close()` is idempotent. `--simulate` (used by `make run-local`) runs the same lifecycle with a simulated display (no SPI/GPIO). | ✅ implemented (219 local tests) |
| R-EINK-11 | **Slideshow:** starts only after the banner has completed; picks a photo from the SQLite library, loads it (EXIF orientation, crop-fit to panel `width`×`height`), shows it, puts the display to deep sleep keeping the image visible, then waits `interval_minutes` from DB settings (default 1, read from DB each cycle, must be > 0). Random among **visible** photos with the lowest `display_count` (fair rotation; counts differ ≤ 1); hidden photos excluded; `display_count` increments after a successful show. Load/display errors are logged and the photo skipped for that cycle. The `slideshow: showing <file> (id=<photo id>, display_count=<n>, interval=<n> min)` log is emitted before the display is updated. On exit (SIGINT/SIGTERM) wake the panel, clear the screen, deep-sleep and exit cleanly code 0. Error cleanup clears + sleeps. | ✅ implemented (219 local tests) |
| R-EINK-12 | **SQLite photo library & DB settings:** `data/ukukhumbula.db` (git-ignored, rsync-excluded; path in `config.ini [slideshow] db_path`), tables plural: `photos` (`id`, `filename` UNIQUE, `visible` 0/1, `favorite` 0/1, `display_count` >= 0, `created_at`, `updated_at`) and `settings` (`key` PK, `value`, `created_at`, `updated_at`); ISO-8601 UTC timestamps defaulted on insert, `updated_at` bumped by triggers on update; no users table. First install/run creates DB/tables + an **empty** `photos/` folder (no sample photos, `photos` table has zero rows) and inserts default settings (`interval_minutes=1`, `banner_seconds=5`, `show_banner=true`). Later runs sync `photos` rows from files found in `photos_dir` (new files added, missing removed) preserving metadata/settings. Everything user-changeable lives in DB (including sleep window settings `sleep_enabled`/`sleep_start`/`sleep_end`), `config.ini` only holds app-level config. | ✅ implemented (202 local tests); final Pi run pending |
| R-EINK-13 | **Display colour handling:** `config.ini [display] color_mode` = `auto` (default) / `mono` / `bwr` / `color` / `gray4`. `auto` detects two-buffer drivers (`display(black, red)`) and splits black/red masks; single-buffer colour drivers receive full-colour RGB photos (stored as full-colour JPEG by the uploader) and apply their own ink palette/quantization at display time; mono/bwr/gray4 remain supported. `mono` 1-bit dithered B/W; `bwr` black/white/red palette; `color` RGB to driver palette; `gray4` uses drivers with `init_4Gray`/`Init_4Gray` + `getbuffer_4Gray`/`display_4Gray`. `display.sleep()` deep-sleeps keeping the image; `display.close()` clears + deep-sleeps (idempotent). | ✅ implemented (local tests); final Pi run pending |
| R-EINK-14 | **Fresh install = no photos + empty-state screen:** a fresh installation has **no photos** — `photos/` is created empty and the `photos` table has zero rows (no sample photos are committed or auto-generated). `make install-deps` (and app first run fallback) runs `python -m ukukhumbula.init_library` to create the empty photos dir + DB/tables/settings; idempotent, preserves existing photos/metadata/settings. When there are no visible photos, after the banner (if enabled) the app renders/shows a simple plain message screen **"No photos found" / "Add photos to get started"** (plain centered regular-weight Alkatra text, panel size; no stripes/bold) for **5 minutes / 300 seconds** (`NO_PHOTOS_MESSAGE_SECONDS`), logs it, then wakes, **clears the screen**, deep-sleeps and exits cleanly (exit code 0). Run the app again after adding photos. Dev/test sample photos may be kept locally in the ignored `photos/` folder (never committed; `photos/` is excluded from rsync so each device keeps its own photos). | ✅ implemented (202 local tests); Pi display check pending |
| R-EINK-15 | **Photo upload/import tool (generic typed module):** `bash scripts/rpi/memorias3-uploader <file-or-dir>` (`python -m ukukhumbula.upload`) reads supported images, EXIF-orients, center-crop-fits/resizes (LANCZOS; no stretching) to configured `width`×`height`, **skips vertical/portrait photos (height > width) and photos smaller than the panel in both dimensions with a message** (no file/DB row), colour-manages embedded ICC profiles (e.g. Display P3) to sRGB, applies user tweaks `--brightness`/`--contrast`/`--sharpness`/`--saturation` in order saturation/colour -> brightness -> contrast -> optional sharpness as Pillow enhancement factors (defaults Brightness 1.10 / Contrast 1.20 / Sharpness 1.30 / Saturation 1.30; finite >= 0; inputs such as 1.10 or 0.90; displayed with two decimals; 1.00 = unchanged), saves **full-colour JPEG** (`.jpg`, resolution sized for the configured panel; no upload-time palette quantization/dithering — the display driver applies its palette at display time), writes to `photos_dir` with collision-safe names (`_2`, `_3`...; `--overwrite` preserves metadata), inserts `photos` metadata rows and reports each new photo’s DB `id`; supports `--recursive`/`--config`/`--fresh` (fresh deletes all existing photo files + DB photo rows, keeps settings). Generic panel detection in `panel.py` inspects the selected/custom driver source for its `putpalette` RGB palette, two-buffer B/W/Red display, 4-gray support or mono conversion so the configured display format is recognized/labelled automatically. Running with no source on a terminal opens an interactive bordered wizard prompting input path, recursion, mode (Append/Overwrite/Fresh with fresh confirmation), brightness/contrast/sharpness/saturation, and displays resolved output folder (installed default `/opt/memorias3/photos`); relative `photos_dir`/`db_path` resolve from the config file directory. CLI uploads each file in an isolated worker subprocess (300s timeout); worker SIGKILL/OOM and unexpected per-file exceptions become failures and the batch continues; final TUI/plain summary lists all failed filenames/reasons; TUI header/summary shows Source, Output, Display, Mode, Recursive and adjustment values. Web Upload Photos card mirrors the same options: adjustment sliders (defaults Brightness 1.10 / Contrast 1.20 / Sharpness 1.30 / Saturation 1.30, two-decimal step 0.01), Append (default)/Overwrite/Fresh-start modes (fresh confirmation modal -> `POST /api/library/reset` clears all files + DB rows preserving settings), Output folder from `/api/status`, uploaded/skipped/failed progress summary, and Cancel upload (AbortController stops batch/current request, keeps completed files/selection, resets controls; server tolerates cancelled responses); web uploads use the same full-colour JPEG pipeline, skip rules, collision/overwrite behavior, isolated per-file worker (300s timeout/OOM reporting), and `/api/upload?...&fresh=1` single-file fresh reset parity. CLI handles SIGINT/SIGTERM by terminating active worker, keeping completed files, showing interrupted summary and exiting code 0. Input formats: Pillow common (jpg/jpeg/png/webp/bmp/gif/tif/tiff/ppm/tga/pcx/ico/dds/jp2 etc.), HEIC/HEIF/AVIF via optional `pillow-heif`, RAW/DNG (dng/cr2/cr3/nef/arw/orf/rw2/raf/pef/srw/...) via optional `rawpy` with clear missing-codec errors; Pi `install-deps.sh` installs `pillow-heif==1.8.1` + `rawpy==0.28.0` (64-bit ARM wheels) into `.deps/`; pyproject extra `formats`. Generic OOP module `uploader.py` (`PhotoUploader`, `SourceImageLoader`, `DisplayImageConverter`, `ImageAdjustments`, `UploadReport`) supports `upload_path`/`upload_directory`/`upload_bytes`/`upload_image` for future web uploader; CLI class `UploadCommand` in `upload.py`. | ✅ implemented (257 local tests); Pi install/tool check pending |
| R-EINK-16 | **Daily sleep window (DB settings):** `sleep_enabled` seeded `true`, `sleep_start` seeded `01:00`, `sleep_end` seeded `07:00` (`HH:MM` 24h local time; invalid values warn + fall back to 01:00/07:00; overnight windows supported; start inclusive, end exclusive; disabled or start==end = no sleep window). During the active window the app **clears the screen** and shows **once** only one regular-weight **"Sleeping..."** text (~16 px at 600×448; `height//28` clamped 10..16, width-fitted so the full text is always displayed) at a **random position keeping the whole text readable**; the position does **not change** during that sleep period — it stays until sleep ends; each time sleep is (re-)enabled, a new random position is chosen (different from previous when possible). No partial refresh is supported by `epd5in65f` (full `Clear`/`display` only). Waits via `stop.wait(seconds_until_end)`; when the window ends logs `sleep mode ended; resetting and refreshing display`; the first slideshow update calls `display.open()` (init/reset) then `display.clear()` (full refresh/clear) before showing the photo/message and resumes. Startup banner is skipped if app starts during the window. Ignores sleep when disabled/start==end. `--sleep-mode`/`--sleep` shows sleep screen once until stopped (skips banner/photos). | ✅ implemented (202 local tests); final Pi run pending |
| R-EINK-17 | **App run modes (optional CLI args):** `--sleep-mode` (alias `--sleep`) forces sleep mode immediately (sleep screen only, no banner/photos) until stopped; `--photo ID_OR_FILENAME` shows only the selected photo (DB id or filename in photos dir, resolved by `resolve_photo`) forever until stopped, skipping banner and slideshow and not changing `display_count`; the two flags are mutually exclusive. Missing/invalid selector raises `PhotoSelectionError` → CLI logs error, exit 1. | ✅ implemented (202 local tests); final Pi run pending |
| R-EINK-18 | **Single-instance lock:** starting the app acquires a non-blocking exclusive lock `InstanceLock(<db_path>.lock)` (default `data/ukukhumbula.lock`, file kept for reuse; released in `finally`/on crash by OS). If another instance holds it, the new process logs `another instance is already running (pid <pid>) (lock: <path>); exiting` and returns exit code **3** without touching display/photos; applies to normal, `--sleep-mode` and `--photo` runs; uploader/init tools are not blocked. | ✅ implemented (202 local tests); final Pi run pending |
| R-EINK-19 | **Bounded FIFO in-memory loaded-photo history:** `PhotoHistory`/`HistoryEntry` (`photo_history.py`) keeps recently loaded photos (`photo_id`, `filename`, PIL `image`) in a fixed-size FIFO deque; every successfully loaded slideshow photo is appended before display; capacity from DB setting `photo_history_limit` (seeded `10`, user-configurable in DB, must be integer >= 0; 0 disables; invalid/negative warns + falls back to 10), re-read each cycle with resize (shrinking evicts oldest). `entries()` oldest→newest, `latest()`, `rewind(steps)` for previous photos (1 = previous), `remove(photo_id)` (removes deleted photo entries and preserves cursor), `clear()`; internal history cleared on slideshow exit to release images; injectable `history` for API/web/future rewind UI. | ✅ implemented (202 local tests); final Pi run pending |
| R-EINK-20 | **Built-in web UI + control API (hostname-based):** app starts `WebServer` (stdlib `ThreadingHTTPServer`) in a background thread; `config.ini [web]` holds `host` (default `0.0.0.0`), `port` (default `80`), `hostname` (empty = auto `<system-hostname>.local`; no scheme/port), all ini-level not DB. Access by hostname `http://<hostname>:<port>/`; banner QR opens same URL (`show_banner(..., qr_data=config.web.base_url())`). API: status (includes visible_count/photos_count/favorite_count)/settings/photos paginated+search/thumbnail/preview/control/upload/GET+PATCH photo visible+favorite + DELETE `/api/photos/<id>` (physically deletes file + SQLite row, clears image cache and history, 404 if missing). UI: Bootstrap 5 dark theme + Font Awesome icons (CDN), primary-blue/neutral accent (no yellow default), mobile-first responsive; menus Status (default, auto-refreshes every 3 s; six equal-height cards in responsive 3/2/1-column layout: Current photo (compact thumbnail), Slideshow, Photos, Display, Sleep window, Uptime) with lifecycle phase labels (`phase`: Initiating for banner/startup, Loading while loading photo/refreshing e-ink, Displaying when photo shown/waiting/paused, Sleeping only for app sleep mode/window, Terminating on interruption/cleanup; Offline when app not running/API unreachable) and live next-photo countdown (`Displaying · next in 1m`/`45s`, same duration format as Favorites-only button, from control `next_change_in_seconds`, local 1 s tick; paused freezes `Displaying · next in ...`), current photo name + full-image thumbnail matched to the panel/photo aspect ratio (no letterboxing), mode status `Banner`/`Sleeping`/`Running`, Previous(primary)/Pause(warning)/Resume(info)/Next(success) plus Sleep now (danger; sleeps now, wakes at scheduled `sleep_end`) and Wake up now (info; wakes immediately and resumes slideshow) controls — control buttons enabled/disabled by status: Slideshow -> Previous(if history)/Pause-Resume/Next/Sleep now/Show now enabled; Sleeping -> only Wake up now; paused -> Previous/Next disabled (Resume enabled); Banner/Idle/No photos/Single photo -> playback controls disabled; Wake up now disabled while awake — (no controls guide/help text), professional card/form styling, optimistic immediate UI updates before the slow e-paper refresh with buttons disabled during any in-progress operation, history thumbnails highlighting the currently displayed photo with a primary border (no Latest label) and clickable to open the shared photo-details modal (Show now disabled for currently displayed photo; favorite/visibility/delete available); Upload Photos (drag/drop, selected previews, Output folder from status.photos_dir, Brightness/Contrast/Sharpness/Saturation sliders, Upload mode radio group Append default / Overwrite / Fresh start with confirmation modal -> POST /api/library/reset once before batch, uploaded/skipped/failed progress summary, results with DB ids + thumbnails, short format list JPG/PNG/WEBP/HEIC/HEIF/RAW/DNG only; vertical skip message only when such a photo is uploaded); List Photos (formerly See Photos; search + Bootstrap grouped filter buttons All/Hidden/Favorites, responsive 3/4/6-column grid, max 60 photos per page with pagination controls and no page-size selector, small thumbnails, shown-count overlay auto-refreshed every 5 s while the page is active, one-line filenames, click modal with preview, Visible/Favorite/Display count as pill badges, Show now (disabled for currently displayed photo) + visible/favorite toggles + Delete photo with Bootstrap confirmation modal performing physical file+DB deletion; toast notifications top-right below navbar with status colours success/error/warning/info); Settings: each group is a full-width card with fields inside in a responsive 3-column row: Startup banner (Show banner toggle first, then duration; blank+disabled when off), Sleep schedule (Sleep enabled toggle first, then start/end times; blank+disabled when off), Slideshow (interval, slideshow order dropdown fair/random/sequential/newest, favorites-only duration in hours with decimals, history limit). Control API actions: pause/resume/toggle_pause/next/previous/show_now/show_history/sleep_now/wake_now/favorites_only (visible favorites only for DB setting `favorites_only_hours` in-memory timer, hours/decimals supported, countdown in button, fallback to normal when none remain); history entries include `current` for the displayed entry, status includes `history_index` (selected by history cursor/index so duplicate photos highlight only the current entry); repeated previous requests queue as steps; background status polling pauses during an in-flight action. Single right-aligned header Refresh button (card/list Refresh/Reload buttons removed) reloads data for the active page (status/photos/settings/upload); no periodic auto-refresh timer; all action/control/header buttons disabled while loading photo/e-ink refresh (`phase == loading`) and during in-flight actions; `/api/status` uses SQL aggregate counts, `/api/photos` filters/searches/paginates in SQL, and thumbnails/previews use a bounded in-memory cache with ETag/304 + `Cache-Control: private, no-cache` (browser revalidates so fresh uploads/overwrites never show stale cached images). | ✅ implemented (209 local tests); final Pi run pending |
| R-EINK-22 | **Release packaging & CI:** CI (`.github/workflows/ci.yml`) runs lint + pytest on every push/PR (Python 3.14 only). Push/PR to `release/**` runs `release.yml`: semantic versioning via `paulhatch/semantic-version@v6.0.2` (`version_from_branch: true`, `tag_prefix: ""`, `fetch-depth: 0`; `release/v0.0` -> sequential patch `0.0.20`, `0.0.21`, ...), lint/test, `RELEASE_VERSION` passed to `scripts/package_release.sh` building versioned wheel (`uv build --wheel` in temp tree; fonts bundled) and `dist/memorias3-<version>-rpi.zip`; uploads artifacts and on push creates GitHub Release tag `<version>` with wheel+zip assets. Zip contains `memorias3-installer` (styled progress steps; fresh-install prompts for config values: display/color mode, web host/port/hostname, heartbeat LED/pin, photos folder and DB path; only missing apt packages; downloads pinned Waveshare driver files directly; installs qrcode/pillow-heif/rawpy and wheel; initializes photo library; installs/enables/restarts `memorias3.service` for auto-start on boot), `memorias3` CLI (`start|stop|restart|status|logs|enable|disable`), `config.ini`, wheel and README. | ✅ implemented (217 local tests) |
| R-EINK-21 | **Heartbeat status LED:** optional calm PWM heartbeat LED via gpiozero `PWMLED` on configurable BCM GPIO pin (`config.ini [heartbeat] enabled/pin`; default enabled true, pin 22); smooth cosine breathing ~2.4 s; stopped/off/closed on exit; skips hardware on `--simulate`; config validates pin 0..27 and rejects Waveshare display-reserved pins `{8,10,11,17,18,24,25}` (SPI CE0/MOSI/SCLK, RST, PWR, BUSY, DC). | ✅ implemented (202 local tests); final Pi run pending |

**Verification record — dependency install (2026-12-26):** `make install-deps` output
on the Pi:

```text
==> Checking system dependencies on <pi-host> with <RPI_DIR>/.venv/bin/python (Python 3.13.5)
==> Installing Waveshare e-Paper driver into <RPI_DIR>/.deps (ref d28b3c4cfc78)
==> Verifying imports and driver constants
--> epd5in65f ready: 600x448, 7 colours
--> pillow 11.1.0, numpy 2.2.4, spidev 3.6, gpiozero 2.0.1
==> Dependencies installed cleanly.
```

Re-run was clean and idempotent; `make doctor` shows ok for Python deps, Waveshare
driver and SPI. No panel refresh has been performed yet.

**Verification record — configurable display (2026-12-26):** `config.ini` defaults to
`driver = epd5in65f`, `width = 600`, `height = 448` (app logs
`display=epd5in65f size=600x448`). `make install-deps`: fresh install selects
`epd5in65f (600x448)`, installs the pinned library, reports
`waveshare_epd.epd5in65f ready: 600x448`; a second run reports
`already installed ... (skipping download)` and is clean. Switching `[display]` to
`epd7in5_V2` 800×480: installer reports `epd7in5_V2 (800x480)` → `already installed`
→ `waveshare_epd.epd7in5_V2 ready: 800x480`, `make doctor` ok; restored to
`epd5in65f` 600×448. Local: 24 tests pass, lint clean. Committed as the checkpoint
commit before banner work (at the user's request).

**Verification record — banner screen (2026-12-26):** 51 pytest tests pass, lint clean:
config `banner_seconds` defaults/validation (shipped config value not hardcoded — it is
intentionally 10 s for development, code default 5 s); banner copy/styles/sizes (Alkatra
weight 700 "Memorias 3" header ~95 px with top padding; Alkatra weight 500 "Project
Ukukhumbula" ~19 px and weight 700 "Ujjal Dey" line ~14 px at the bottom; no italic, no
date/time); QR rendering + exact centred placement lower on the panel (top at 50% height);
7-colour palette stripes; single bundled font check (only Alkatra.ttf exists); display
adapter lifecycle/errors (fake driver); cleanup on full duration, interruption and error;
CLI clean exit code 0 with clear+sleep on both SIGINT and SIGTERM (subprocess tests).
Preview saved at `logs/banner-preview.png`. On the Pi: `make install-deps` installed
`qrcode 8.2` into `.deps/` cleanly; `make doctor` all essential checks ok; earlier banner
layouts ran cleanly on `epd5in65f` (shown, cleared + deep sleep, exit 0). Final
Alkatra-only banner ran on Pi 2026-12-26: exit 0 (`showing for 30s`, `done; cleaning up display`); final 19/14 px tweak covered by tests + preview. Committed and pushed 2026-12-26.

**Verification record — slideshow/photo library (2026-12-26):** 202 pytest tests pass,
lint clean; covers SQLite schema with exactly plural tables `photos` + `settings` and
`created_at`/`updated_at` columns/triggers, fresh install creating an empty `photos/`
dir + empty `photos` table + default DB settings, install init CLI
(`python -m ukukhumbula.init_library`) idempotent/preserving photos, sync preserving
metadata/settings, fair least-displayed random selection, hidden/skip/failure
handling, no-photos message screen rendered after the banner and logged, no-photos message
shown for 30s then full cleanup (wake/clear/deep sleep) and exit, DB-driven `banner_seconds`/
`show_banner`/`interval_minutes`, slideshow cleanup, CLI subprocess banner-then-
slideshow ordering and SIGINT/SIGTERM exit 0, display colour modes, and banner/no-
photos screen rendering. Final Pi hardware run of the slideshow/empty screen pending.
**Files:** `photos.py`, `photo_library.py`, `sleep_schedule.py`, `init_library.py`, `epaper.py`, `uploader.py`, `upload.py`,
`slideshow.py`,
`tests/test_photos.py`, `tests/test_photo_library.py`, `tests/test_init_library.py`,
`tests/test_upload.py`, `tests/test_sleep_schedule.py`, `tests/test_sleep_screen.py`,
`tests/test_instance_lock.py`, `tests/test_photo_history.py`, `tests/test_slideshow.py`,
`tests/test_slideshow_control.py`, `tests/test_heartbeat.py`, `tests/test_web_server.py`; removed old sample-generator modules (`seed_photos.py`,
`seed.py`, `test_seed_photos.py`) and old draft naming (`media`, `library`, `samples`).
Uncommitted pending user commit request.

### 6.2 Open questions — confirm before implementing app behaviour

- ✅ **Image source (answered):** local `photos/` folder (`config.ini [slideshow]
  photos_dir`); fresh install starts empty (no sample photos) and users upload their
  own photos.
- ✅ **When to refresh (answered):** every `interval_minutes` from DB `settings`
  (default 1, read each cycle); panel deep-sleeps between refreshes keeping image.
- ✅ **Image selection (answered):** random among visible photos with the least
  `display_count` (fair rotation); `display_count` persisted in SQLite; hidden
  (`visible=0`) excluded; failed displays don't increment the count.
- ✅ **Image processing (answered):** EXIF orientation applied, crop-fit (`ImageOps.fit`)
  to panel resolution; colour handling is display-type aware via `color_mode`.
- 🚧 **How it runs:** currently foreground via `make run` until interrupted; systemd
  service switching (`Type=simple` + restart policy) still open for confirmation.
- ❓ **Control/monitoring:** any web page, API, buttons, or specific logging needs
  beyond the current sliding logs + SQLite metadata?
- ✅ **Favourites:** **Favorites only** control in Status starts an in-memory timer
  configured by `favorites_only_hours` (default 6h, decimals supported; not persisted
  across restarts); only visible favorite photos are shown (including when Next is
  clicked), label/countdown use the configured duration, clicking resets the timer,
  and it automatically reverts to normal fair selection after expiry or early if no
  favorites remain.

Confirmed environment: Raspberry Pi 4 Model B Rev 1.4, Debian GNU/Linux 13 (trixie),
aarch64, Python 3.13.5, SPI enabled.

## 7. Constraints

- Build only confirmed requirements; ask/capture open questions before adding scope.
- **Banner constraints:** keep the confirmed banner copy/styling/order fixed unless the
  user asks to change it — centred single column, order header (top) → QR code (low) →
  attribution lines (bottom); **"Memorias 3"** largest in Alkatra weight 700 (max 82%
  panel width, padding below top stripe); **"Project Ukukhumbula"** Alkatra weight 500
  (no italic, ~19 px) and **"Designed and Built by **Ujjal Dey**."** with Ujjal Dey
  weight 700, rest 500, smaller (~14 px); **no date/time**; QR centred low (top at 50%
  height; dynamically encodes `config.web.base_url()` from `[web] hostname/port`, not
  hardcoded); 7-colour palette; **single font
  only: **Alkatra.ttf + Alkatra-OFL.txt** under `assets/fonts/` — no Montserrat or other
  font families (never rely on system fonts). Banner `banner_seconds` (default 5) and
  `show_banner` (seeded true) live in the
  SQLite `settings` table along with `interval_minutes` (default 1); `config.ini` is
  app-level only (`[display] driver`, `width`, `height`, `color_mode`; `[slideshow]
  photos_dir`, `db_path`). Don't hardcode current user values in tests. The display must
  always be cleared and put to deep sleep on start, normal finish and error;
  Interruptions (SIGINT/SIGTERM) wake the panel, clear the screen and deep-sleep,
  keeping clean exit code 0.
- **Data & fresh install / photos:** runtime SQLite DB lives under `data/` and is
  git-ignored and rsync-excluded; `photos/` is git-ignored and starts **empty** on a
  fresh installation (no sample photos committed or auto-generated). With no visible
  photos the app shows **"No photos found" / "Add photos to get started"** after the banner (if
  enabled) for 30 seconds, then clears the screen, deep-sleeps and exits cleanly.
  Dev/test sample photos may be kept in the ignored local `photos/` folder but
  never committed (`photos/` is excluded from rsync so each device keeps its own
  photos). Tables are plural (`photos`, `settings`) with `created_at` and
  `updated_at`; no users table. All user-changeable settings are DB-driven.
- All code must follow section 5 (PEP 8/ruff, DRY, modular layout, 24×7 efficiency, no
  leaks) and section 4 (running log with proper format and 7-day rotation).
- Never commit unwanted, generated or sensitive files/info: `deploy.conf`, `.env*`,
  `.venv/`, `.deps/`, `.idea/`, caches, `__pycache__/`, `*.pyc`, `logs/`, `*.log`,
  build output, `uv.lock` (generated by uv), `.DS_Store`, SSH keys/tokens, or real IP
  addresses/hostnames/usernames/remote paths in tracked docs (use placeholders like
  `<pi-host>`, `<RPI_DIR>`). Review `git status` / staged files before every commit.
- The e-ink draft in `git stash` (`stash@{0}`) is unapproved reference only; do not
  restore it without the user's explicit request.

## Change log

- **2026-12-26:** Initial requirements captured — product definition, remote-dev
  workflow, Phase 0 hello-world boilerplate (verified on the Pi), living-docs rules,
  Phase 1 e-ink open questions and constraints.
- **2026-12-26:** Added project Git repo `origin` = `git@github.com:ujjaldey/Ukukhumbula.git`
  (template remote kept as `template`); recorded commit/push policy (commit significant
  development, push after features or on explicit request); added R-DEV-12
  sensitive-data rule; scrubbed real Pi IP/hostname/path from tracked docs; initial
  Phase 0 commit created locally, not pushed.
- **2026-12-26:** Added logging requirements R-LOG-1..4: running log file + console,
  daily rotation at midnight, 7-day retention with automatic pruning of old logs,
  configurable location, logs git-ignored/not synced/never committed; reinforced
  "no generated or unwanted files in Git" constraint.
- **2026-12-26:** Added R-LOG-5 (proper log-line format with ISO-8601 UTC timestamp,
  level, logger, pid, module:function:line, message), R-DEV-13 (PyCharm IDE; no VS Code
  artifacts), and section 5 R-CODE-1..5 (Python best practices/PEP 8, DRY, modular
  organization, 24×7 efficiency, no memory/handle leaks); code split into `cli.py` /
  `app.py` / `logging_setup.py`; VS Code templates and `.vscode/` generation removed.
- **2026-12-26:** Phase 1 started. Confirmed display: Waveshare 5.65inch e-Paper
  Module (F), 600×448, 7 colours, driver `waveshare_epd.epd5in65f`. Added R-EINK-2..7
  (hardware, wiring/SPI, driver API, clean install script `make install-deps` with
  pinned Waveshare library in `.deps/`, panel care, 7-colour rendering). Verified
  install, imports, buffer conversion and `make doctor` on the Pi; updated remaining
  open questions.
- **2026-12-26:** Added R-EINK-8 — configurable display selection for any Waveshare
  e-Paper panel via `config.ini` `[display]` (`driver`, `width`, `height`; dev default
  `epd5in65f` 600×448); app loads/logs it, installer reads config and skips/fetches +
  verifies the selected driver & resolution, doctor validates it; verified fresh
  install, skip-on-rerun and switch to `epd7in5_V2` 800×480 and back. Updated
  R-DEV-11 and constraints: **never commit unless the user explicitly asks** (ask
  first). README instructions updated with display/config/install steps. Committed
  as the checkpoint commit before banner work (at the user's request).
- **2026-12-26:** Added R-EINK-9 (banner screen: "Memorias 3" largest, "Project
  Ukukhumbula" / "Designed and Built by Ujjal Dey.", local timestamp format, sample QR,
  bundled OFL fonts, `banner_seconds` config) and R-EINK-10 (lifecycle:
  reset/clear on start, clear+deep sleep on finish/interrupt/error, clean exit 0 on
  SIGINT/SIGTERM, `--simulate`). Dependency bounds documented (`pillow>=10`,
  `qrcode>=8.0,<8.3`, Pi pinned `qrcode==8.2`, Python 3.9+ / remote 3.13.5). Verified
  56 tests, lint clean, Pi banner run exit 0; docs updated; uncommitted pending user
  request to commit.
- **2026-12-26:** Banner design refinements per user feedback: single centred column
  order header → sub header → QR → date/time; final header copy **"Memorias 3"** in
  **Alkatra** (variable font, weight 700, capped to 82% width ≈95 px at 600×448;
  tried Abril Fatface and Poppins ExtraBold first), "Ukukhumbula" italic,
  "Ujjal Dey" bold with **"Designed and Built by Ujjal Dey."** on a smaller second line
  (~74% of line 1), date/time smaller and black (10 px). Bundled fonts are
  Alkatra.ttf + Montserrat-Medium/MediumItalic/Bold.ttf with OFL files.
  `config.ini banner_seconds` confirmed user-editable by user (later set to 10); tests updated not to
  hardcode it. 56 tests pass; preview saved at `logs/banner-preview.png`; final styling
  Pi run pending at that stage (later verified).
- **2026-12-26:** Final banner adjustments per user feedback: removed date/time; removed
  italic styling and deleted Montserrat-MediumItalic.ttf; moved attribution lines
  ("Project Ukukhumbula" plain Medium ~19 px; "Designed and Built by Ujjal Dey." with
  bold Ujjal Dey ~14 px) to the bottom; moved QR lower (top at 50% height); added top
  padding to the Alkatra "Memorias 3" header (centre at 25% height). 53 tests pass,
  preview at logs/banner-preview.png. Final layout verified on Pi 2026-12-26: exit 0,
  banner shown 30 s on epd5in65f, cleared + deep sleep, no leftover process.
  Later committed and pushed on user request.
