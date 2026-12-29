# AGENTS.md — guide for OpenCode (and human contributors)

This is the living context document for **UKUKHUMBULA**. Read it together with
[`requirements.md`](requirements.md) before making any change. Both files are kept
up to date as development progresses — updating them is part of every task, not an
afterthought.

_Last updated: 2026-12-26_

## Project snapshot

- **Name:** UKUKHUMBULA — a personal, Python-based Raspberry Pi IoT project.
- **End goal:** display images on an e-ink display attached to the Raspberry Pi.
- **Display (confirmed):** Waveshare **5.65inch e-Paper Module (F)** — 600×448 px,
  7 colours (black, white, green, blue, red, yellow, orange), SPI (SPI0 CE0; DC=GPIO25,
  RST=GPIO17, BUSY=GPIO24; DIN/MOSI pin 19, CLK pin 23, CS pin 24), driver
  `waveshare_epd.epd5in65f` (`EPD`, methods `init/Clear/getbuffer/display/sleep`).
  The panel is selectable in **`config.ini`** (`[display] driver`, `width`, `height`;
  default dev panel `epd7in3e` 800×480) so any Waveshare e-Paper panel can be used;
  the installer, doctor and app read that config.
- **Current phase:** Phase 1 in progress — display hardware, configurable display
  selection, dependencies, the **banner screen** and the **photo slideshow + SQLite
  photo library** are implemented. Hardware/banner were verified on the Pi earlier
  (Pi 4 Model B Rev 1.4, Debian 13 trixie, Python 3.13.5, SPI enabled, user in
  `spi`/`gpio` groups); slideshow/library/no-photos/uploader changes are covered by **257 local tests**
  and need a final Pi run.
  - **Banner** (only shown when DB setting `show_banner` is true; first-run seed is
    currently false for now though intended seed is true): centred single-column in
    order **"Memorias 3"** (largest, Alkatra weight 700, max 82% panel width ≈95 px at
    600×448, top padding), QR code at 50% height encoding the configured web UI URL
    (`config.web.base_url()`, derived from `[web] hostname/port`; not hardcoded), attribution lines at bottom: **"Project Ukukhumbula"** (Alkatra weight 500,
    no italic, ~19 px) and **"Designed and Built by **Ujjal Dey**."** (Ujjal Dey
    weight 700, rest 500, ~14 px). No date/time. **Single bundled OFL font only**:
    `assets/fonts/Alkatra.ttf` (+ `Alkatra-OFL.txt`). Duration DB `banner_seconds`
    (default 10 s).
  - **Slideshow:** starts only after the banner completes; uses `photos/` (empty on a
    fresh install, user uploads their own photos; local dev/test samples stay in the
    ignored folder) and SQLite `data/ukukhumbula.db` (git-ignored, rsync-excluded;
    tables plural `photos` + `settings`, both with `created_at`/`updated_at`). When
    there are no visible photos it shows the **"No photos found" / "Add photos to get started"**
    screen for 5 minutes (300s), then clears the screen and exits cleanly. Picks random visible photo with lowest
    `display_count` (fair), shows it, deep-sleeps keeping image, waits DB
    `interval_minutes` (default **1 minute**) and increments the count. DB settings:
    `interval_minutes=1`, `banner_seconds=5`, `show_banner=true`,
    `sleep_enabled=true`, `sleep_start=01:00`, `sleep_end=07:00`, `photo_history_limit=10` (daily local-time
    sleep window: skips banner if starting inside it, pauses slideshow/waits until end,
    then resumes; clears screen and shows only a small "Sleeping..." text at a random
    readable position, shown once per sleep period and stays until sleep ends; new
    random position each sleep period; settings read each cycle). Optional CLI
    modes: `--sleep-mode`/`--sleep` (forced sleep screen until stopped) and
    `--photo ID_OR_FILENAME` (one photo forever, no slideshow/banner); mutually exclusive.
    `config.ini` holds only app-level config (`[display] driver/width/height/
    color_mode`; `[slideshow] photos_dir/db_path`).
  - **Clean interruption/cleanup:** on SIGINT/SIGTERM (Ctrl-C, systemd stop) the wait
    is interrupted immediately and the app **wakes the panel, clears the screen to white
    and deep-sleeps** before exiting cleanly (code 0). Every normal end, timeout and
    error cleanup does the same wake + clear + deep-sleep; `close()` is idempotent.
  - **Fresh install = no photos + empty-state screen:** a fresh installation creates
    `photos/` empty and the DB `photos` table with zero rows (no sample photos are
    committed or auto-generated). `install-deps.sh` runs `python -m
    ukukhumbula.init_library --config config.ini` (also app first-run fallback) which
    creates the empty dir + DB/tables/settings (`interval_minutes=1`,
    `banner_seconds=5`, `show_banner=1`); idempotent and preserves existing data.
    When no visible photos exist, after the banner (if enabled) the app renders/shows
    a simple plain **"No photos found" / "Add photos to get started"** message
    (`render_no_photos` in `banner.py`, plain regular-weight Alkatra text, no
    stripes/bold) for **5 minutes / 300 seconds** (`NO_PHOTOS_MESSAGE_SECONDS` in `slideshow.py`),
    logs it, then wakes, clears the screen, deep-sleeps and exits cleanly (code 0).
    Dev/test sample photos may be kept locally in the ignored `photos/` folder
    (never committed; `photos/` is excluded from rsync so each device keeps its own
    photos).
  - **Photo uploader tool (OOP/typed generic module, implement 2026-12-26):**
    `uploader.py` classes (`PhotoUploader`, `SourceImageLoader`, `DisplayImageConverter`,
    `ImageAdjustments`, `UploadReport`, `UploadedPhoto`, `UploadFailure`,
    `DisplayFormat`, `ImageFormatSupport`, `UploadError`/`ImageLoadError`/
    `UploadSourceError`) are UI-independent and reusable by the future web uploader
    (`upload_path`/`upload_directory`/`upload_bytes`/`upload_image`); thin CLI class
    `UploadCommand` in `upload.py`; Pi wrapper `scripts/rpi/memorias3-uploader`.
    Converts supported inputs (`jpg/jpeg/png/webp/bmp/gif/tiff/ppm/tga/pcx/ico/dds/jp2`,
    HEIC/HEIF/AVIF via optional `pillow-heif`, RAW/DNG via optional `rawpy`) to
    display-sized **full-colour JPEG** files matching the original ImageProcessor logic
    (ICC→sRGB, center-crop/LANCZOS fit to panel width×height; adjustments in order
    saturation/colour -> brightness -> contrast -> optional sharpness as factors with
    defaults **Brightness 1.10 / Contrast 1.20 / Sharpness 1.30 / Saturation 1.30**
    (up to two decimals; `1.00` = unchanged); no uploader-side
    palette/BMP conversion), **skips
    vertical/portrait and too-small (both dimensions) images with a message**, writes
    `.jpg` to `photos/` with collision `_2`/`_3` naming or `--overwrite`, inserts/keeps
    DB `photos` rows (`register_photo`, `get_photo_id`) and reports each photo's DB `id`;
    CLI output/log lines include `id=<n>`. Slideshow `showing` log (with `id`) is emitted
    **before** updating the display. CLI uploader has a bordered setup wizard when run
    with no path (input, recursive, Append/Overwrite/Fresh modes,
    brightness/contrast/sharpness/saturation),
    displays resolved output folder (installed `/opt/memorias3/photos`), resolves config
    relative paths from config dir, isolates each file in a worker subprocess with
    per-file error/OOM reporting and full failed-filename summary; Fresh mode clears all
    photos + DB photo rows (keeps settings). `install-deps.sh` installs
    `pillow-heif==1.8.1` + `rawpy==0.28.0` (64-bit ARM wheels) into
    `.deps/`; `pyproject.toml` optional extra `formats`.
- **Rule of thumb:** build only what `requirements.md` lists as confirmed. If the
  user asks for something new, capture it in `requirements.md` first (mark confirmed
  vs. open question), then implement.

## How development works

- Code is written and edited locally on the user's **MacBook** in this project folder,
  git branch `develop`.
- Code is **executed on the remote Raspberry Pi over SSH** through the Makefile and
  `scripts/`. Do not try to run Pi-only things on the Mac.
- **IDE:** the user uses **PyCharm** (`.idea/` is local and git-ignored). Do not add
  VS Code files or generate `.vscode/` folders; keep all tooling IDE-agnostic
  (`make` + plain scripts work from PyCharm's terminal or any shell).
- Git remotes:
  - `origin` = `git@github.com:ujjaldey/Ukukhumbula.git` — this project's own repo
    (created empty by the user; no push yet).
  - `template` = `https://github.com/ujjaldey/Raspberry-PI-Remote-Development.git` —
    the remote-development template the project started from (reference only).
- Git workflow: **never commit anything unless the user explicitly asks — ask the
  user before every commit.** When the user approves, commit locally on `develop` with
  a clear message. **Push to `origin` only after finishing a feature/milestone, or
  when the user asks explicitly** — never push to `template`. Check
  `git branch -vv` before pushing (use `git push -u origin develop` if there is no
  upstream).
- Pi connection lives in local, git-ignored `deploy.conf` (template:
  `deploy.conf.example`). Read it locally when needed; **never copy its contents** (host/IP,
  username, port, remote directory) or any real IP/hostname/remote path/username into
  tracked docs, code, commits or logs stored in the repo — use placeholders such as
  `<pi-host>`, `<pi-user>`, `<RPI_DIR>`. Known local facts: passwordless key SSH works,
  Python 3.13.5, aarch64, `rsync` present.
- Local tooling: `uv` (manages `.venv` and Python), `pytest`, `ruff`, `make`.
- Local tests/lint never need the Pi: `make test`, `make lint`, `make format`.
- **Pi dependencies:** `make install-deps` syncs and runs
  `scripts/rpi/install-deps.sh` on the Pi. It ensures apt packages `python3-pil`,
  `python3-numpy`, `python3-spidev`, `python3-gpiozero` (plus `python3-pip`, `git`),
  checks SPI (`/dev/spidev0.0`) and installs the Waveshare e-Paper library pinned to
  commit `d28b3c4cfc78eef1c6cd6e6e3013654e449d2864` into the project-local `.deps/`
  folder with `pip --target --no-deps --no-cache-dir` (no sudo / no system Python
  pollution).
  The script reads `[display] driver/width/height` from `config.ini`: it skips the
  download when the selected driver is already in `.deps/`, otherwise installs the
  pinned library; it then verifies the driver module has an `EPD` class and its
  `EPD_WIDTH`×`EPD_HEIGHT` match `config.ini`. It also installs `qrcode==8.2` into
  `.deps/` if `qrcode` is not importable (needed for the banner QR code). Re-run
  `make install-deps` after switching panels. `.deps/` is git-ignored and excluded
  from rsync.
- **Python versions & bounded deps:** keep code Python 3.9+ compatible (local Mac and
  CI; `requires-python = ">=3.9"`); the remote Pi runs Python 3.13.5. `pyproject.toml`
  dependencies are bounded to `pillow>=10`, `numpy>=1.24` and `qrcode>=8.0,<8.3` (qrcode 8.3+ requires
  Python 3.10, so do not raise the bound while 3.9 support is required). Pi installer
  pins `qrcode==8.2`; update `scripts/rpi/install-deps.sh` whenever deps change.
- **Pi Python path:** `scripts/rpi/env.sh` (sourced by `python.sh`, `debug.sh`,
  `run.sh` via `python.sh`) resolves the project `.venv` Python and exports
  `PYTHONPATH=$ROOT/src:$ROOT/.deps`. Use `scripts/rpi/python.sh` (or `make python`)
  rather than calling `python3` directly when testing dependencies.

## Commands cheat sheet

| Command | What it does |
| --- | --- |
| `make help` | List targets |
| `make install` | `uv sync --extra dev` (local dev env) |
| `make install-deps` | Sync to Pi + install e-Paper system packages, Waveshare driver and qrcode in `.deps/` |
| `make doctor` | Health check: tools, deploy.conf, SSH, Pi Python, e-Paper deps/driver/qrcode, SPI, debugpy, sudo, service |
| `make test` | Run pytest locally (no Pi) |
| `make lint` / `make format` | ruff check + format check / auto-format |
| `make run [ARGS=...]` | Sync to Pi + run `python -m ukukhumbula` there (shows banner, logs lifecycle) |
| `make run-local [ARGS=...]` | Run the same app on the Mac with `--simulate` (no hardware) |
| `make run-remote [ARGS=...]` | Run last-deployed code on the Pi (no sync) |
| `make deploy` | Sync code to the Pi + prepare its venv (no run) |
| `make script ARGS="path.py"` | Run a project `.py` file on the Pi (no sync) |
| `make python ARGS="..."` | Run the Pi's Python directly |
| `make debug [ARGS=...]` | Sync + debugpy on Pi (127.0.0.1:5678) + SSH tunnel |
| `make debug-script ARGS="path.py"` | Same, for any project `.py` file |
| `make service-install` | Sync + install/enable/restart the systemd unit |
| `make logs` / `status` / `restart` / `stop` | Service management on the Pi |
| `./scripts/remote.sh ssh "<cmd>"` | Arbitrary shell command on the Pi |

Sync only happens in `make run`, `make debug`, `make debug-script`, `make deploy`,
`make service-install`. Everything else runs what is already on the Pi.

## Ground rules for agents

1. **Read first:** `AGENTS.md`, `requirements.md`, and relevant source/scripts before
   changing anything.
2. **No jumping ahead & banner constraints:** don't implement unrequested or unconfirmed
   features. Phase 1 app behaviour beyond the banner still needs the user's answers to
   the open questions. Keep the confirmed banner requirements intact unless the user
   asks to change them: centred single-column order header (top) → QR code (low) →
   attribution lines (bottom); **"Memorias 3"** largest in Alkatra weight 700 (max 82%
   width, top padding); **"Project Ukukhumbula"** Alkatra weight 500 (no italic) and
   **"Designed and Built by **Ujjal Dey**."** with Ujjal Dey weight 700, rest 500, on a
   smaller second line; **no date/time**; QR encodes `config.web.base_url()` from
   `[web] hostname/port` (not hardcoded); **single font only: Alkatra** (`assets/fonts/Alkatra.ttf` + OFL, no other font
   families); 7-colour palette; on start, normal finish, SIGINT/SIGTERM interruption
   and error always wake, clear the screen and deep sleep; clean exit 0. Slideshow/DB/
   seed-photo rules are in `requirements.md` R-EINK-11..14.
3. **Keep the living docs current:** after every meaningful change, update
   `requirements.md` (requirements, decisions, status, open questions) and this file
   (state, code map, progress log). **Always update the instructions in `README.md`**
   (end-user setup/run directly on the Raspberry Pi) and `DEVELOPMENT.md` (developer
   workflow on the Mac + remote Pi over SSH) whenever setup, dependencies, install
   steps, commands, display hardware or configuration change — they must always
   reflect how to install and run the project. Keep `llms.txt` consistent too.
4. **Be factual:** mark unverified things as TBD; record real outputs/checks. Don't
   claim a remote run unless you actually ran it.
5. **Verify before finishing:** run `make lint` and `make test`; for anything that runs
   on the Pi, run `make run` (or the relevant remote command) and report the real
   output. Use `make doctor` when SSH/Pi setup is in doubt.
6. **Git workflow & secrets:** **never commit anything until the user explicitly asks
   — ask the user before every commit.** When they ask for a commit, commit locally on
   `develop` with clear messages. **Push only after finishing a feature/milestone, or
   when the user explicitly asks** — and only to `origin` (`Ukukhumbula`), never to
   `template`. Record significant changes (including uncommitted work awaiting
   approval) and approved commits/pushes in the progress log below.
   - **Never commit unwanted, sensitive or generated files:** `deploy.conf`, `.env*`,
     SSH keys, tokens, passwords, certificates, `.venv/`, `.idea/`, `.vscode/`, caches
     (`.pytest_cache/`, `.ruff_cache/`), `__pycache__/`, `*.pyc`, `logs/`, `*.log`,
     build output, `uv.lock`, or `.DS_Store`. They are git-ignored — keep it that way,
     and don't force-add them.
   - **Never commit sensitive info:** no real IP addresses, hostnames, usernames,
     remote paths, or `deploy.conf` contents in tracked docs/code. Use placeholders
     (`<pi-host>`, `<pi-user>`, `<RPI_DIR>`).
   - **Before every commit:** review `git status --short` and
     `git diff --cached --stat`; if anything unexpected, generated or sensitive appears,
     unstage it (`git restore --staged <file>`) and fix `.gitignore`.
7. **Compatibility:** keep Python code working on 3.9+ (`from __future__ import
   annotations`; no 3.10+-only syntax such as `match`). Pi currently runs 3.13.5.
8. **Keep Pi-only dependencies out of the local venv** so `make test` stays portable.
   Put hardware/vendor imports behind lazy imports inside hardware/display modules
   when they exist.
9. **Keep scripts/terminal-friendly:** plain `bash` + `make`, no IDE requirement. Update
   `Makefile` help text whenever targets change. No VS Code or other editor-specific
   files are generated; PyCharm's `.idea/` stays local and ignored.
10. **Paused draft:** `git stash list` has `stash@{0}` — "wip: e-ink app draft (paused;
    hello-world boilerplate first)". It was written before the user asked to stop and
    do hello-world first. Treat it as unapproved reference only; don't restore it
    without the user's explicit request.

## Coding standards & 24×7 efficiency

All development code must follow these rules (tracked as `R-CODE-1..5` in
`requirements.md`):

- **Style & best practices:** PEP 8 enforced by `ruff` (line length 100, target py39,
  rules `E,F,I,UP,B,SIM`); type hints on functions; docstrings on modules/public
  functions; `pathlib` over string paths; context managers for resources; no dead code
  or commented-out blocks; stdlib first, add dependencies only when needed.
- **Organization & modularity:** single-responsibility modules under
  `src/ukukhumbula/`: `cli.py` = argument parsing + entry point, `app.py` = core
  application logic, `logging_setup.py` = logging/rotation, `__main__.py` = module
  entry shim. New features get new focused modules (e.g. display/images layers later),
  not a bloated `app.py`. Tests mirror the module layout; shared pytest fixtures live
  in `tests/conftest.py`.
- **DRY:** no duplicated logic in code, scripts or tests. Extract shared helpers,
  fixtures and constants (e.g. one shared formatter for console + file handlers,
  `announce_debug()` in `remote.sh`, shared logging cleanup fixture in `conftest.py`).
- **Efficiency on the Pi (24×7):** keep CPU and memory low. No busy-wait loops — wait
  on `threading.Event.wait()` / sensible sleeps/intervals. Keep state bounded (no
  unbounded lists, dicts, caches, queues or histories). Process items one at a time
  and release large objects (images/buffers) when done. Use lazy imports for heavy or
  hardware-only libraries. Prefer stdlib and simple data structures.
- **No leaks / no overhead:** always close files, images, handles, logging handlers
  and subprocesses (context managers or explicit `close()`); replace/close old logging
  handlers when reconfiguring; no leaked threads or file descriptors. Handle
  `SIGINT`/`SIGTERM` and exit cleanly; log per-cycle errors and keep running instead of
  crashing the service. Log with lazy `%s` args (`log.info("%s", value)`), not eager
  f-strings, and avoid logging inside hot loops.
- **Logging format (mandatory):**
  `<ISO-8601 UTC timestamp with ms> <LEVEL:8> <logger> [<pid>] <module>:<function>:<line> - <message>`
  e.g. `2026-12-26T10:00:00.000Z INFO     ukukhumbula [12345] app:run:27 - Hello, World!`.
  `setup_logging()` once in `cli()`; console + file handlers share one
  `IsoUtcFormatter`. Running log: `logs/ukukhumbula.log`, daily midnight rotation,
  7-day retention with automatic pruning (`logs/` git-ignored, excluded from rsync).
  Never write ad-hoc log files elsewhere. Loggers named `ukukhumbula` /
  `ukukhumbula.*`.
- Keep the `AGENTS.md` progress log as the long-term development history (condensed,
  milestone-level); per-run runtime logs live in `logs/` and auto-rotate.

## Banner screen requirements (confirmed — keep intact)

- **Layout & copy (centred single column, in order):**
  1. Header **"Memorias 3"** at the top — largest text, Alkatra variable font weight 700,
     capped to 82% of panel width (~95 px on 600×448), with padding below the top
     stripe (centred at ~25% of panel height).
  2. **QR code**, centred and placed low on the panel (top at 50% of panel height; via
     `qrcode`; dynamically encodes `config.web.base_url()` built from `[web]
     hostname/port`, not hardcoded).
  3. Attribution lines near the bottom (just above the bottom stripe), all in Alkatra:
     **"Project Ukukhumbula"** — weight 500, **no italic** (~19 px at 600×448);
     **"Designed and Built by **Ujjal Dey**."** — "Ujjal Dey" weight 700, rest weight
     500, smaller (~74% of line 1, ~14 px).
  4. Final small regular-weight version line **`Version <version>`** below the attribution
     lines (above the bottom stripe).
  5. **No date/time** (removed at the user's request).
- **Fonts:** **single font only — Alkatra** (`assets/fonts/Alkatra.ttf` +
  `Alkatra-OFL.txt`, variable weight 400-700: `BOLD_WEIGHT = 700` for header and "Ujjal
  Dey", `BODY_WEIGHT = 500` for the rest). No other font families or files (Montserrat,
  Poppins, Abril, italic all removed). Never depend on system fonts (Pi has none).
- **Palette:** 7-colour panel inks (BLACK, WHITE, GREEN, BLUE, RED, YELLOW, ORANGE).
- **Lifecycle (`banner.show_banner` + `display.WaveshareDisplay`):** open/reset panel →
  clear → show banner → wait `banner_seconds` (config.ini `[display]`; code default 5 s,
  current config.ini 10 s intentionally; must be > 0) → always `close()` (Clear + deep
  sleep). SIGINT/SIGTERM sets the stop event → wait interrupted → clear + sleep → clean
  exit code 0. Errors propagate after cleanup; CLI logs the error and returns 1.
  `--simulate` uses `SimulatedDisplay` (same lifecycle, no SPI/GPIO; used by
  `make run-local`).
- **Constraints:** keep the copy/styling/order/fonts fixed unless the user asks; never
  leave the panel uncleared/unpowered-down on any exit path; QR encodes `config.web.base_url()` from `[web] hostname/port` (not hardcoded).
- **Preview:** render locally to check visuals before flashing; current preview saved at
  `logs/banner-preview.png` (git-ignored).

## Code map (current state)

- `src/ukukhumbula/__init__.py` — package docstring + `__version__ = "0.1.0"` +
  `app_version()` (wheel metadata fallback).
- `src/ukukhumbula/__main__.py` — `python -m ukukhumbula` entry shim → `cli.cli()`.
- `src/ukukhumbula/cli.py` — `parse_args()` (`--name`, `--config`, `--simulate`,
  `--log-file`), `cli()`: sets up logging, loads/validates `config.ini` (or
  `UKK_CONFIG`), installs SIGINT/SIGTERM handlers (log + set stop event), calls
  `app.run(name, config, stop=stop, simulate=args.simulate)`; returns 2 on invalid
  config, 1 on display errors, 0 otherwise (including clean interrupt).
- `src/ukukhumbula/app.py` — core logic: `greet(name)`, `runtime_info()`,
  `run(name, config, *, stop=None, display=None, simulate=False)` logs the greeting,
  `host=/machine=/python=/executable=`, `display=<driver> size=<W>x<H>
  banner_seconds=<n>s`, then calls `banner.show_banner()` and returns whether the
  banner completed.
- `src/ukukhumbula/banner.py` — `render_banner()` (centred single-column layout, one
  font Alkatra: weight 700 "Memorias 3" top with padding, QR low at 50% height, weight
  500 "Project Ukukhumbula" + weight 700 "Ujjal Dey" attribution lines at bottom at
  19/14 px, final small `Version <version>` line, 7-colour stripes, no date/time), `render_qr()`,
  `show_banner()` lifecycle
  (open → clear → show → wait `banner_seconds` → always close/cleanup).
- `src/ukukhumbula/display.py` — `Display` protocol, `DisplayError`,
  `WaveshareDisplay` (lazy import of `waveshare_epd.<driver>`, validates resolution,
  init/Clear/getbuffer/display; `close()` = Clear + sleep, idempotent),
  `SimulatedDisplay`, `create_display(config, simulate=False)`.
- `src/ukukhumbula/config.py` — `DisplayConfig(driver, width, height, color_mode)`
  with `.module` (`waveshare_epd.<driver>`), `SlideshowConfig(photos_dir, db_path)`, `Config`, `config_path()`
  (arg > `UKK_CONFIG` > `./config.ini`), `load_config()` + `ConfigError` validation.
- `src/ukukhumbula/slideshow_control.py` — `SlideshowControl`/`WaitResult`: pause/resume/next/previous/show-now/sleep-now/wake-now/status shared with web API.
- `src/ukukhumbula/web_server.py` + `web_ui.html` — stdlib HTTP server + JSON API + Bootstrap/FontAwesome responsive dark web UI.
- `src/ukukhumbula/heartbeat.py` — `HeartbeatLed` PWM heartbeat LED; config rejects display-reserved GPIO pins (8,10,11,17,18,24,25), default pin 22.
- `src/ukukhumbula/photo_history.py` — `PhotoHistory`/`HistoryEntry`: bounded FIFO in-memory loaded-photo history + `rewind(steps)`, capacity from DB `photo_history_limit` (seed 10).
- `src/ukukhumbula/instance_lock.py` — `InstanceLock`/`InstanceAlreadyRunningError`: single-instance POSIX flock next to DB (`<db_path>.lock`), second CLI instance exits 3.
- `src/ukukhumbula/sleep_screen.py` — `SleepScreenRenderer`: "Sleeping..." text (~16 px, width-fitted), random readable position, shown once per sleep period (no periodic refresh).
- `src/ukukhumbula/sleep_schedule.py` — `SleepSchedule` dataclass: HH:MM parsing/validation, local window activity incl. overnight, `next_end(now)`, `seconds_until_end(now)`.
- `src/ukukhumbula/epaper.py` — Waveshare `6-color.act`/`N-color` palettes, ICC→sRGB conversion, recommended e-ink enhancement defaults, Atkinson/Floyd–Steinberg/none dithering to exact palette RGB.
- `src/ukukhumbula/panel.py` — generic driver-source inspection (`putpalette` RGB palette, two-plane BWR, 4-gray, mono `convert('1')`) with bundled-panel fallbacks; selecting display in installer/config is the single source of truth.
- `src/ukukhumbula/uploader.py` — generic class-based photo uploader service (formats loader with EXIF-based early vertical skip/lower-memory decoding, ICC/colour adjustments, full-colour JPEG conversion, DB registration, isolated per-file CLI worker mode, `fresh` reset via `reset_photo_library`).
- `src/ukukhumbula/upload.py` — `UploadCommand` CLI (`python -m ukukhumbula.upload`): bordered TUI with setup wizard (input path, recursion, Append/Overwrite/Fresh mode, brightness/contrast/sharpness/saturation defaults 1.10/1.20/1.30/1.30, two decimals), Output folder shown), worker progress/failure summary listing all failed filenames, config-dir-relative output paths.
- `scripts/rpi/memorias3-uploader` — Pi wrapper for the upload tool.
- `src/ukukhumbula/logging_setup.py` — `setup_logging()`, `prune_old_logs()`,
  `log_file_from_env()`, `IsoUtcFormatter`, `LOG_FORMAT`, `LOG_RETENTION_DAYS = 7`
  (`backupCount = 6` daily backups), `UKK_LOG_FILE` / `UKK_LOG_DIR`.
- `config.ini` — app config; `[display] driver = epd7in3e`, `width = 800`,
  `height = 480`, `color_mode = auto`, `[web] host/port/hostname`, `[heartbeat] enabled/pin`; banner defaults 5 s/show_banner true;
  default dev panel Waveshare 7.3" E (`epd7in3e`); change for any Waveshare panel).
- `assets/fonts/` — single bundled OFL font: `Alkatra.ttf` (variable 400–700) +
  `Alkatra-OFL.txt`. No other fonts in the app.
- `tests/conftest.py` — autouse logging-handler cleanup fixture + `RecordingDisplay`
  test double.
- `tests/test_app.py`, `tests/test_cli.py`, `tests/test_config.py`,
  `tests/test_banner.py`, `tests/test_display.py`, `tests/test_logging_setup.py`,
  `tests/test_photos.py`, `tests/test_photo_library.py`, `tests/test_init_library.py`,
  `tests/test_upload.py`, `tests/test_slideshow.py` — 116 pytest tests total (core logic, CLI/config/simulate, SIGINT/SIGTERM clean exit,
  config validation, banner copy/styles/QR/palette/cleanup, single-font check, display
  adapter, logging format/rotation/7-day pruning).
- `scripts/deploy.sh` — rsync laptop → Pi (exclusions incl. `.deps/`, `logs/`) +
  `scripts/rpi/bootstrap.sh`.
- `scripts/remote.sh` — laptop-side runner: `run`, `script`, `python`, `install-deps`,
  `debug`, `debug-script`, `logs`, `status`, `restart`, `stop`, `service-install`, `ssh`.
- `scripts/doctor.sh` — read-only health check (also Python deps, selected display
  config + Waveshare driver resolution, SPI).
- `scripts/rpi/env.sh` — sourced helper: resolves `$PYTHON` (project `.venv` else
  system python3) and exports `PYTHONPATH` with `src/` + `.deps/`.
- `scripts/rpi/python.sh` — sources `env.sh`, then runs the Pi's Python.
- `scripts/rpi/run.sh` — `python.sh -m ukukhumbula "$@"`.
- `scripts/rpi/install-deps.sh` — config-driven Pi dependency installer: reads
  `[display]` from `config.ini`; apt packages if missing; SPI/group checks; skips the
  download when the selected driver is already in `.deps/`, otherwise installs the
  pinned Waveshare library; installs `qrcode==8.2` into `.deps/` if missing; verifies
  the `EPD` class, `EPD_WIDTH`×`EPD_HEIGHT` match `config.ini` and the qrcode library;
  idempotent.
- `scripts/rpi/debug.sh` — same under `debugpy` on `127.0.0.1:$DEBUG_PORT`.
- `scripts/rpi/bootstrap.sh` — creates `.venv --system-site-packages --without-pip`,
  prints interpreter.
- `scripts/rpi/install-service.sh` — renders/installs `deploy/memorias3.service`.
- `deploy/memorias3.service` — systemd template (`Type=simple`, `Restart=on-failure`).
- `packaging/memorias3-installer` + `packaging/scripts/memorias3-uploader` and `packaging/scripts/memorias3-uninstaller` +
  `packaging/memorias3` — release zip installer (styled progress, prompts all config
  values with existing defaults on reinstall, installs deps/wheel, enables
  `memorias3.service`, installs CLI `memorias3 start|stop|restart|status|logs` plus
  helper commands directly in `/usr/local/bin/`: `memorias3-installer`,
  `memorias3-uploader`, `memorias3-uninstaller`).
- `scripts/package_release.sh` — builds wheel (`uv build --wheel`) + zip package.
- `.github/workflows/release.yml` — on push/PR to `release/**`, lint/test + wheel/zip
  build + artifact upload.
- `deploy.conf.example` — template; `deploy.conf` is local/git-ignored.
- `.github/workflows/ci.yml` — ruff + pytest on every push/PR, Python 3.14 only.
- `README.md` (end-user setup/install/run **directly on the Raspberry Pi**),
  `DEVELOPMENT.md` (developer workflow from the MacBook over SSH to the Pi),
  `AGENTS.md` (contributor/agent guide), `requirements.md` (living requirements),
  `llms.txt` (LLM summary).

## Conventions

- Ruff: line length 100, target py39, lint rules `E,F,I,UP,B,SIM`.
- Tests: `tests/`, `pythonpath = ["src"]`, run with `uv run pytest -q`.
- Package lives in `src/ukukhumbula/`; console entry point
  `ukukhumbula = "ukukhumbula.cli:cli"`.
- Third-party dependencies in `pyproject.toml`: `pillow>=10`, `numpy>=1.24` and `qrcode>=8.0,<8.3`
  (Python 3.9+ compatible; qrcode 8.3+ requires Python 3.10). Remote Pi runs Python
  3.13.5. Pi dependencies: apt `python3-pil`, `python3-numpy`, `python3-spidev`,
  `python3-gpiozero`; Waveshare `waveshare_epd` (pinned commit) and `qrcode==8.2`
  installed into `.deps/` by `make install-deps`, git-ignored, rsync-excluded. Never
  `sudo pip install` into system Python; never commit `.deps/`.
- Fonts: **Alkatra only** — `assets/fonts/Alkatra.ttf` (+ `Alkatra-OFL.txt`), rendered
  via `banner.py` (`BOLD_WEIGHT = 700`, `BODY_WEIGHT = 500`); never depend on system
  fonts and don't add any other font family. Cache fonts with bounded `lru_cache`.
- Banner code/format constraints: see "Banner screen requirements" above; don't alter
  copy, styling/order, layout positions, QR placeholder or lifecycle without the user's
  request. No date/time and no italic. `config.ini` is user-editable (e.g.
  `banner_seconds = 10` is intentional) — don't hardcode its current value in tests or
  docs assertions.
- Display selection lives only in `config.ini` `[display]` (`driver`, `width`,
  `height`), parsed by `config.py`; don't hardcode a panel/driver in app logic. The
  dev default is `epd7in3e` 800×480. Any Waveshare `waveshare_epd` driver can be
  selected; after changing it, run `make install-deps` + `make doctor` and update
  README/tests/config docs. Never hardcode panel dimensions in the install script.
- **Git:** never commit unless the user explicitly asks; ask before every commit.
- `uv.lock` is generated by `uv`; it is git-ignored and never committed (it stays in
  the local working copy and is regenerated by `uv sync` / `uv lock`).
- No VS Code/editor-specific files or templates; PyCharm `.idea/` is local/ignored.
- Docs use plain Markdown; keep them skimmable and current.

## Progress log

- **2026-12-26 — setup:** Cloned `Raspberry-PI-Remote-Development` into the project
  folder (branch `develop`). Confirmed passwordless SSH to the Pi configured in local
  `deploy.conf` (Python 3.13.5, aarch64, rsync present). User supplied local
  `deploy.conf` (connection values intentionally not recorded here).
- **2026-12-26 — paused draft:** An earlier e-ink draft (app/display/images/tests)
  was built before the user asked to stop; it is parked in `git stash` (`stash@{0}`)
  and is not approved scope.
- **2026-12-26 — Phase 0 hello-world boilerplate:** Reset to minimal boilerplate:
  package renamed to `ukukhumbula`, hello-world app, tests, renamed scripts and
  oneshot service unit, trimmed Makefile, AGENTS.md / requirements.md / README /
  llms.txt. Initial local commit `499e1f2` on `develop` (not pushed).
- **2026-12-26 — verified on Pi:** `make run` synced to `<RPI_DIR>` on the Pi and logged
  (host/path redacted in this tracked doc):
  ```text
  Hello, World!
  from host=<pi-host> machine=aarch64 python=3.13.5 executable=<RPI_DIR>/.venv/bin/python
  ```
- **2026-12-26 — running log:** Added `logging_setup.py` (console + daily rotating
  file `logs/ukukhumbula.log`, midnight rotation, 7-day retention, automatic pruning,
  `UKK_LOG_FILE`/`UKK_LOG_DIR`/`--log-file`). `logs/` git-ignored and excluded from
  rsync; `.gitignore` covers keys, logs, generated artifacts and `uv.lock`.
- **2026-12-26 — proper log format, modularization, PyCharm cleanup:**
  - One shared `IsoUtcFormatter` for console + file:
    `<ISO-8601 UTC ms> <LEVEL> <logger> [<pid>] <module>:<function>:<line> - <message>`.
  - Split `app.py` (core logic) from new `cli.py` (args + entry); `__main__.py` calls
    `cli.cli()`; entry point updated to `ukukhumbula.cli:cli`. Tests split into
    `test_app.py`, `test_cli.py`, `test_logging_setup.py` with shared `conftest.py`.
  - Removed VS Code support: deleted `editors/vscode/`, `.vscode/` generation in
    `deploy.sh`, local `.vscode/`; `remote.sh` debug hints are IDE-agnostic and share
    `announce_debug()`. Documented PyCharm as the IDE (`.idea/` local/ignored).
  - Added coding-standards / 24×7 efficiency rules to this file and
    `requirements.md` (`R-CODE-1..5`, `R-LOG-5`, `R-DEV-13`).
  - `make lint` clean, `make test` → 12 passed; `make run` on the Pi logged the new
    format (`app:run:27` / `app:run:28`) and wrote `logs/ukukhumbula.log` on the Pi.
    Committed locally on `develop` (not pushed).
- **2026-12-26 — Phase 1 started: display + dependencies:** User confirmed display is
  Waveshare 5.65inch e-Paper Module (F) (manual reviewed): 600×448, 7 colours, SPI0
  CE0, DC=GPIO25, RST=GPIO17, BUSY=GPIO24, driver `waveshare_epd.epd5in65f`. Added
  `scripts/rpi/install-deps.sh`, `scripts/rpi/env.sh` (shared Python/PYTHONPATH
  helper; DRY), `make install-deps`, `remote.sh install-deps`, doctor checks for
  Python deps/Waveshare driver/SPI, `.deps/` gitignore + rsync exclude. Documented the
  display, wiring table, `make install-deps` steps and panel-care rules in `README.md`
  (plus `llms.txt`/`requirements.md`; rule added: always update README instructions).
  Verified on the Pi (Pi 4B, Debian 13 trixie, Python 3.13.5): install clean and
  idempotent (pillow 11.1.0, numpy 2.2.4, spidev 3.6, gpiozero 2.0.1; driver pinned at
  `d28b3c4cfc78`), buffer conversion offline (white 0x11 / red 0x44 / black 0x00,
  134400 bytes), `make doctor` ok. No panel refresh performed yet. App behaviour still
  pending open questions.
- **2026-12-26 — configurable display selection (checkpoint commit before banner
  work, per user request):** Added `config.ini` with `[display] driver/width/height` (dev default
  `epd5in65f`, 600×448) and `src/ukukhumbula/config.py` (`load_config`, `config_path`,
  `ConfigError`, `DisplayConfig`/`Config`). CLI gets `--config` / `UKK_CONFIG`;
  `app.run(name, config)` logs `display=<driver> size=<W>x<H>`; tests split into
  `test_config.py` + updated `test_cli.py`/`test_app.py` (24 pass, lint clean).
  `install-deps.sh` now reads the selected display from config.ini, skips the pip
  download when that driver is already in `.deps/`, otherwise installs the pinned
  Waveshare library, and verifies the `EPD` class + `EPD_WIDTH`×`EPD_HEIGHT` match
  config. `doctor.sh` validates the selected display config + driver dynamically.
  Verified on Pi: fresh install, skip-on-rerun, and simulated switch to
  `epd7in5_V2` 800×480 then back to `epd5in65f` 600×448; make doctor ok. README/llms
  updated. **Git rule: never commit unless the user explicitly asks; ask first.**
  (The earlier dependency commit `ba2c3cd` happened before this rule; this checkpoint
  was committed at the user's explicit request before starting banner work.)
- **2026-12-26 — banner screen (committed & pushed 2026-12-26 on user request):**
  Added `banner.py` (final centred single-column banner: **"Memorias 3"** at top in
  Alkatra variable font wght 700 (~95 px at 600×448, max 82% width, padding below top
  stripe, centre at 25% height); centred QR via `qrcode==8.2` placed low encoding
  dynamic `config.web.base_url()` (not hardcoded)
  (top at 50% height); attribution lines near bottom — "Project Ukukhumbula" Alkatra
  weight 500 (~19 px, **no italic**) and "Designed and Built by **Ujjal Dey**." with
  Ujjal Dey weight 700, smaller (~14 px, 74% of line 1); **no date/time**; **single
  font only: `assets/fonts/Alkatra.ttf` + `Alkatra-OFL.txt`** (Montserrat/Poppins/Abril
  and italic files removed)), `display.py` (`WaveshareDisplay` lazy
  adapter with clear+deep-sleep cleanup, `SimulatedDisplay`, `create_display`),
  `banner_seconds` config (code default 5 s; config.ini currently 10 s intentionally),
  CLI `--simulate` + SIGINT/SIGTERM handlers with clean exit 0, `make run-local` uses
  `--simulate`, deps `pillow>=10` + `qrcode>=8.0,<8.3` (Pi installer installs
  `qrcode==8.2` into `.deps/`, doctor checks it). Preview saved at
  `logs/banner-preview.png`. Tests: 51 pass, lint clean (includes clean exit on
  SIGINT/SIGTERM and cleanup on error/interrupt). Final Alkatra-only layout Pi run:
  verified 2026-12-26, exit 0 (30 s banner on epd5in65f, cleared + deep sleep; final 19/14 px tweak covered by tests + preview). Docs updated with banner instructions/constraints. Previous
  configurable-display checkpoint committed `ef1be6d`.
- **2026-12-26 — slideshow + SQLite photo library + palette seed photos + fast interrupt
  (uncommitted):** Added `photos.py`, `photo_library.py` (SQLite `photos` + `settings` tables
  with `created_at`/`updated_at` and update triggers, DB-driven seeding from files in
  `photos/`, settings `interval_minutes`, `banner_seconds`, `show_banner`), `slideshow.py`
  (fair random least-displayed selection, DB interval read each cycle, display deep-sleep
  between photos, error skipping), display colour modes (`auto`/`mono`/`bwr`/`color`/`gray4`,
  two-plane detection, `sleep()`), config `[slideshow]` + `[display] color_mode`. Removed old
  draft names (`media`, `library`, `samples`). Added 5 committed palette-only seed PNGs in
  `photos/` (exact 7 panel colours, flat fills; fixes faded/dithered look), interval default
  now **1 minute** (updated local `data/ukukhumbula.db` and Pi DB), `show_banner` seeded
  **false for now** (intended true; `banner_seconds` default 10). Fast interrupt during dev:
  earlier fast-interrupt shortcut (skipped clear on signal) was later removed; current
  behavior always wakes, clears and deep-sleeps on signal as well as normal/error exit. 87 tests pass, lint clean. Docs updated. Final Pi slideshow run still pending.
- **2026-12-26 — sample seeding replaced by empty fresh install + no-photos screen
  (uncommitted):** Removed display-aware sample generator (`seed_photos.py`, `seed.py`,
  `test_seed_photos.py`) after user requested fresh installs have no photos. Added
  `init_library.py` CLI (run by install-deps) creating empty `photos/` + DB/tables/default
  settings; `ensure_library()` no longer takes display/seeds and creates empty photos dir.
  Added `render_no_photos()` screen ("No photos found" / "Add photos to get started") shown for 30s then clear+exit, after
  the banner (if enabled) when no visible photos exist for 30s, then clears the screen,
  deep-sleeps and exits cleanly. Local dev/test sample photos may be
  kept in ignored `photos/` (not committed; `photos/` is excluded from rsync).
  Docs/tests updated; **96 tests pass**, lint clean. Final Pi verification pending.
- **2026-12-26 — photo upload/convert tool (uncommitted):** Added generic OOP/typed
  `uploader.py` (`PhotoUploader` service reusable by CLI and future web uploader;
  `SourceImageLoader` for Pillow formats + optional `pillow-heif` HEIC/HEIF/AVIF +
  optional `rawpy` RAW/DNG; `DisplayImageConverter` crop-fit to panel size and convert
  to `mono`/`bwr`/`gray4`/`color7`/RGB by `color_mode`/driver with AST two-plane
  detection; `ImageAdjustments` brightness/contrast/sharpness/saturation; collision
  rename or `--overwrite`; DB row registration returns photo id), CLI class
  `UploadCommand` in `upload.py`, wrapper `scripts/rpi/memorias3-uploader`. Uploads print
  and log `id=<photo id>`; slideshow `showing` log (including id) now emitted before
  showing photo. `install-deps.sh` installs `pillow-heif==1.8.1` + `rawpy==0.28.0` (64-bit ARM wheels)
  into `.deps/`; pyproject extra `formats`. Docs updated. **202 tests pass**, lint clean.
- **2026-12-26 — daily sleep window (uncommitted):** Added `sleep_schedule.py`
  (`SleepSchedule` dataclass: HH:MM validation/fallback, local-time active window incl.
  overnight, seconds until end) and DB settings `sleep_enabled` seed true,
  `sleep_start` seed `01:00`, `sleep_end` seed `07:00`. Slideshow checks the schedule
  each cycle before picking photos: during the window it logs and waits until the end
  (`stop.wait`) without display refreshes, then resumes; app skips the startup banner
  during the window; disabled/start==end disables sleep. Clock injectable via `now_fn`
  for deterministic tests. **202 tests pass**, lint clean. Docs updated.
- **2026-12-26 — sleep screen + forced sleep/single-photo CLI modes (uncommitted):**
  Added `sleep_screen.py` (`SleepScreenRenderer`: "Sleeping..." regular Alkatra at
  regular-weight ~28 px at 600×448, random position inside margins with whole text
  readable, new position every 10 s avoiding previous); slideshow sleep mode now
  clears screen and shows/moves the sleep screen, then resumes after window. CLI/app
  added mutually exclusive `--sleep-mode`/`--sleep` (force sleep screen only, skip
  banner/photos) and `--photo ID_OR_FILENAME` (`resolve_photo`, shows one photo forever
  without slideshow/banner/count change; missing selector -> `PhotoSelectionError` exit
  1). **202 tests pass**, lint clean. Docs updated.
- **2026-12-26 — sleep screen no-rotation + larger font (uncommitted):** Sleep text
  font increased to regular Alkatra ~28 px at 600×448 (`height//16` clamped 10..28,
  width-fitted so full text always fits). Sleep screen is now rendered/shown **once**
  when sleep mode starts (new random readable position each sleep period, avoiding
  previous) and stays until sleep ends; removed periodic 10 s/60 min refreshes.
  Forced sleep mode waits indefinitely. On sleep end, first slideshow update resets
  (open/init) + clears/refreshes before showing photo/message. Partial refresh is not
  supported by `epd5in65f` (full refresh only). **202 tests pass**, lint clean.
- **2026-12-26 — single-instance lock (uncommitted):** Added `instance_lock.py`
  (`InstanceLock`: non-blocking flock on `<db_path>.lock`, writes owner pid; raises
  `InstanceAlreadyRunningError`). `cli()` acquires it before signals/run; a second
  instance logs owner pid/path and returns code 3 without touching display/photos;
  released in finally; applies to all app modes, not uploader. Docs updated. **153
  tests pass**, lint clean.
- **2026-12-26 — bounded FIFO photo history (uncommitted):** Added
  `photo_history.py` (`PhotoHistory`/`HistoryEntry`, fixed-size deque of loaded photos
  with newest access/`rewind(steps)`, resize evicting oldest, clear). Slideshow stores
  every successfully loaded photo before display; capacity from DB setting
  `photo_history_limit` (seed 10, 0 disables, invalid falls back), read/resized each
  cycle; internal history cleared on exit. Docs updated. **202 tests pass**, lint clean.
- **2026-12-26 — web UI/API + heartbeat LED + final sleep/UI refinements (uncommitted):**
  Added `web_server.py`/`web_ui.html` (Bootstrap dark + Font Awesome, mobile-first menus
  Status/Upload/See Photos/Settings; full-width current photo card with thumbnail,
  Previous/Pause/Resume/Next controls with distinct colors, in-memory history strip
  marking Latest, paginated/searchable photo thumbnails with modal metadata and
  visible/favorite PATCH, upload overwrite default checked, settings save, thumbnail
  & preview endpoints), `slideshow_control.py` (pause/next/previous/status shared with
  slideshow), `heartbeat.py` (PWM calm heartbeat on configurable GPIO; default pin 22,
  reserved display pins rejected), `[web]` host/port/hostname and `[heartbeat]`
  config; banner QR encodes hostname-based web UI URL; banner defaults 5 s/show true
  (local + Pi DB updated). Added `photo_library.update_photo_metadata`, previous
  history display, README/DEVELOPMENT/requirements updates. **202 tests pass**, lint clean.
- **Next:** verify slideshow/color modes/no-photos screen/upload tool on Pi; confirm service mode
  and remaining questions. Favorites-only selection is implemented as the
  **Favorites only** control (in-memory timer from DB `favorites_only_hours`; label
  shows configured hours; reverts after expiry; not persisted).
- **2026-12-26 — split docs into user + developer READMEs (uncommitted):** Rewrote
  `README.md` as end-user setup/run instructions for installing directly on the
  Raspberry Pi (`bash scripts/rpi/install-deps.sh`, `bash scripts/rpi/run.sh`,
  `config.ini` display selection, generated sample photos/DB, settings via SQLite,
  adding photos, troubleshooting). Moved the previous dev/remote workflow docs to
  `DEVELOPMENT.md` (Mac + SSH `make` commands, internals, debugging). Updated
  AGENTS/requirements/llms links and rules.

- **2026-12-26 — web UI/control refinements (uncommitted):** Web UI uses a calm
  primary-blue accent (no yellow default; Pause neutral), settings grouped with
  toggles beside fields (banner duration / sleep times blank+disabled when off),
  modal shows Visible/Favorite/Display count as pill badges plus Show now, upload page
  has selected previews/results thumbnails and simplified format text (vertical skip
  message only when uploaded), history highlights the currently displayed photo with a
  primary border, and slideshow controls add Sleep now (until `sleep_end`) / Wake up
  now (immediate resume) with mode status `Banner`/`Sleeping`. `SlideshowControl`
  handles show-now/sleep-now/wake-now; `/api/control` supports all actions; history
  payload marks `current`. Added a clean "How the controls work" guide panel,
  consistent professional card/form styling, and a single right-aligned header Refresh
  button that reloads the current page's data (card/list refresh buttons removed; no
  periodic auto-refresh). Pause is warning, Sleep now danger, Wake up info; while
  sleeping prev/next/pause/sleep are disabled. Control/modal actions update the UI
  optimistically before the e-paper refresh and poll `/api/status` (`waitForStatus`)
  with all action buttons disabled while in progress (double-click safe). Previous
  navigates one entry older from the currently displayed history photo. Clicking the
  Ukukhumbula header now navigates back to Status and `hashchange` navigation is
  handled. Current-photo thumbnail frame now matches the panel/photo aspect ratio so
  the image fills the frame consistently without letterboxing. Removed all help texts
  (controls guide, history FIFO note, upload "saved to photos/" sentence, settings save
  note, modal note) and the per-page selector; See Photos uses fixed 12 per page with
  pagination controls. Settings groups are full-width cards with fields inside in a
  responsive 3-column row, each toggle placed before its fields. Wake up now is disabled while awake (enabled only
  when sleeping); while paused Previous/Next are disabled. Repeated previous requests
  are queued as counted steps (no collapse), previous/next waits allow a full e-paper
  refresh, and periodic background refresh pauses while an action is in flight.
  Control buttons (Previous/Pause-Resume/Next/Sleep now/Wake up now/Show now) are
  enabled/disabled from the current status (Slideshow vs Sleeping vs paused vs
  Banner/Idle/No photos/Single photo). Upload overwrite switch moved to its own row
  below the upload button. Footer updated to "Memorias3 (Ukukhumbula). All rights
  reserved. © Ujjal Dey." with the current year via JS. Photo history now tracks the
  selected entry by cursor/index (duplicates highlight only one entry). Sleep window
  status shows "Disabled" when disabled; paused badge shows "Paused" and active sleep
  window shows "(Active)". "Show now" polls `GET /api/photos/<id>` until the display
  count increments after the e-paper refresh, then updates the open modal and photo
  grid automatically (no manual refresh). Modal meta pills use flex alignment (icon +
  text vertically centered). "See Photos" menu renamed "List Photos"; while that page
  is active, photo counts auto-refresh every 5 s (`refreshPhotoLive`, updates card
  overlays and open modal count without re-fetching thumbnails). History thumbnails
  are clickable: `show_history` jumps the cursor to that oldest-based index via
  `_show_history_at_index`, status includes `history_index`. Slide interval label is
  now "Slide interval" with `minutes` as an attached input-group unit on the right;
  Banner duration uses the same pattern with `seconds`. Settings toggles use a
  `.settings-toggle` wrapper matching input height so toggle and text fields line up
  horizontally. Status "Photos" card now shows `visible · favs · total`
  (`favorite_count` added to `/api/status`); sleep window range is spaced
  (`01:00 – 07:00`). Display status color mode labels are capitalized (`Auto`, `Mono`,
  `BWR`, `Color`, `Gray4`, `RGB`). GitHub Actions CI now runs lint + pytest only on
  Python 3.14 (matrix removed). Added `favicon.svg` (blue camera-retro matching header
  brand) served at `/favicon.svg` and linked in UI; browser page title is `Memorias3`.
  Modal meta pills use balanced padding (.4375rem top / .40625rem bottom, verified
  equal visual gaps at 4x rendering) to center text. Modal "Add to favorites" button
  uses success green; remove uses warning. **212 tests pass**, lint clean. Synced to Pi;
  final Pi web check pending.
- **2026-12-26 — CI + release package + memorias3 service (uncommitted):** CI runs lint
  + pytest on every push/PR (Python 3.14 single version). Added `release.yml` for
  `release/**` push/PR building wheel + `memorias3-<version>-rpi.zip` artifacts via
  `scripts/package_release.sh`; zip contains `memorias3-installer` (display-type prompt, apt +
  pinned Waveshare/decoders + wheel, library init, systemd install), `memorias3` CLI
  (`start|stop|restart|status|logs|enable|disable`), `config.ini`, wheel, README. Wheel
  now bundles Alkatra fonts via hatchling force-include and banner resolves packaged
  assets. Renamed systemd unit/service to `memorias3` across deploy/scripts/docs.
  Added separate user-facing `USER_GUIDE.md` (packaged into zip as `README.md`) with
  install and `memorias3 start|stop|restart|status|logs` commands. Installer display
  menu includes `epd7in3e` (7.3" E, 800×480). Installer pip steps show progress
  (no --quiet; GIT_TERMINAL_PROMPT=0) for slow Waveshare repo downloads. Release workflow
  uses `paulhatch/semantic-version@v6.0.2` (`version_from_branch: true`, empty tag
  prefix, fetch-depth 0) with `release/v0.0` producing sequential patch versions
  (0.0.20, 0.0.21, ...), passes `RELEASE_VERSION` to packaging for versioned wheel/zip,
  and creates GitHub Releases with assets + install instructions on push; PRs
  build/upload artifacts only. USER_GUIDE/README/release notes document downloading
  the public release assets (no auth needed). **218 tests pass**, lint clean.
- **2026-12-26 — interruption cleanup finalised:** Removed the temporary dev fast
  interrupt shortcut (`close(clear=False)` / `fast=` paths and `clear` parameter);
  SIGINT/SIGTERM, normal exits and errors all wake the panel, clear the screen and
  deep-sleep before exit. **219 tests pass**, lint clean.
- **2026-12-26 — no-photo timeout + header Restart App (uncommitted):** No-photo message
  window increased from 30s to 300s (5 minutes) before clearing/exiting. Added header
  **Restart App** button with confirmation dialog → `POST /api/restart` → backend runs
  `memorias3 restart` via subprocess; UI polls `/api/status` and reloads when back.
  Installer/dev unit grant `AmbientCapabilities=CAP_NET_BIND_SERVICE` so user-editable
  `/opt/memorias3/config.ini` can set `port = 80`; reinstall preserves existing
  config completely unchanged (reinstall skips display prompt/doesn't rewrite it).
  Installer grants `/etc/sudoers.d/memorias3` NOPASSWD for systemctl
  start/stop/restart/enable/disable of memorias3.service (uninstall removes it) so
  `memorias3 restart`/web Restart App work non-interactively. Installer deletes the extracted package folder
  after a successful install and creates `~/memorias3 -> /opt/memorias3`. Docs and
  release notes instruct extracting the zip under `/tmp/memorias3-installer` so the
  home symlink path stays free. Installer writes `/opt/memorias3/version.txt`, saves
  the wheel at `/opt/memorias3/wheels/`, skips already-installed deps, and preserves
  config/photos/data/logs on reinstall. Added `memorias3 uninstall [--purge] [--yes]`
  (default keeps config/photos/data/logs for reinstall; purge removes all + symlink).
  App Restart confirmation now uses a custom Bootstrap modal (`#restart-modal`,
  `#btn-confirm-restart`), not browser `window.confirm`. **221 tests pass**, lint
  clean.
- **2026-12-26 — List Photos filter (uncommitted):** Added Bootstrap grouped radio
  buttons (`btn-group` + `btn-check` labels: All / Hidden / Favorites) in List Photos,
  backed by `/api/photos?filter=all|hidden|favorite` combined with search and
  pagination; live count refresh includes the filter. **221 tests pass**, lint clean.
- Docs: repository `README.md` is developer-focused; `USER_GUIDE.md` is end-user
  focused and packaged as `README.md` inside the release zip. Release notes for every
  tag include fresh-Pi install steps (public download URL). Download instructions use
  the public latest-release API (`releases/latest` -> `browser_download_url`) or
  version-specific URL / `gh release download` without requiring authentication.
- **2026-12-26 — public repo docs + /opt README retention (uncommitted):** Repo
  `README.md` rewritten as developer-focused; `USER_GUIDE.md` remains end-user guide and
  is packaged as `README.md` inside the release zip; installer also retains it at
  `/opt/memorias3/README.md`. Public-repo download instructions (latest API /
  version-specific curl / gh, no private/token steps) and release notes template
  updated. **221 tests pass**, lint clean.
- **2026-12-26 — Favorites only control (uncommitted):** Header/slideshow controls add
  **Favorites only** button; `/api/control` action `favorites_only` requires a visible
  favorite photo, sets an in-memory timer configured by DB `favorites_only_hours`,
  wakes the loop to show only visible favorite photos, displays remaining time on the
  button, resets timer on click, and reverts to normal slideshow on expiry (or early
  fallback if no favorites remain; not persisted across restarts). `pick_next_photo`
  gained `favorites_only`. **224 tests pass**, lint clean.
- **2026-12-26 — Favorites-only duration setting (uncommitted):** Added DB setting
  `favorites_only_hours` (default 6.0, positive float, decimals supported) exposed in
  Settings under Slideshow (input with `hours` addon); `/api/control`
  `favorites_only` reads it and sets the in-memory timer (`hours*3600`), UI button label
  reflects configured hours and remaining countdown, toast dynamic. **225 tests pass**,
  lint clean.
- **2026-12-26 — Slideshow order setting (uncommitted):** Added DB setting
  `slideshow_order` (`fair` default / `random` / `sequential` filename A-Z / `newest`
  id desc) exposed as Bootstrap `form-select` dropdown in Settings; `pick_next_photo`
  supports order + `after_photo_id` for sequential/newest wrap; slideshow passes current
  id. **227 tests pass**, lint clean.
- **2026-12-26 — Slideshow next-photo countdown (uncommitted):** `SlideshowControl` tracks
  `set_next_change_in`/`clear_next_change` and reports `next_change_in_seconds` in
  `/api/status` (paused time frozen); slideshow sets countdown around each interval wait;
  Status card shows lifecycle phase (`initiating` for banner/startup, `loading` for
  photo load + e-ink refresh, `displaying` for shown/wait/paused, `sleeping` only for
  app sleep mode, `terminating` on interruption; UI shows `Offline` when API
  unreachable) via `SlideshowControl.phase`; countdown
  `Displaying · next in <duration>` with 1 s local tick and 3 s periodic status/photo
  refresh; shared `formatCountdownDuration` with Favorites-only; paused freezes as
  `Displaying · next in ...`. **229 tests pass**, lint clean.
- **2026-12-26 — installer cwd cleanup fix (uncommitted):** `memorias3-installer` no longer
  deletes the extracted `/tmp/memorias3-installer` directory when the user's shell is
  inside it (prevents `shell-init: error retrieving current directory: getcwd` after
  install); keeps it and prints the cleanup. Docs/release notes `cd` into the extracted
  folder, run `bash memorias3-installer`, then `cd -` and delete temporary files:
  `rm -rf /tmp/memorias3-installer memorias3-<version>-rpi.zip`; if the folder still
  exists it can be safely deleted along with the versioned downloaded zip (no
  `/tmp/memorias3-rpi.zip`).
- **2026-12-26 — disable controls while loading (uncommitted):** Status control buttons,
  modal actions, header Refresh and Restart App are disabled while slideshow phase is
  `loading` (photo load/e-ink refresh) in addition to in-flight actions. **229 tests
  pass**, lint clean.
- **2026-12-26 — default web port 80 (uncommitted):** Changed default `[web] port`
  from 8080 to **80** across `config.py` (`DEFAULT_WEB_PORT = 80`), shipped `config.ini`,
  installer output, release notes, and docs/tests. URLs omit the port suffix on 80
  (`http://<hostname>.local/`); non-80 ports still include `:port`. **229 tests pass**,
  lint clean.
- **2026-12-26 — installer default display epd7in3e (uncommitted):** Installer display
  menu now defaults to **epd7in3e 800×480** (7.3inch E) as option 1; epd5in65f is option 2.
  Docs/release notes updated accordingly.
- **2026-12-26 — README status badges (uncommitted):** Added shields.io badges to repo
  `README.md`: build passing (CI develop), tests 229 passed, release build workflow,
  latest release tag, release downloads, Python 3.14, Raspberry Pi 4B, Debian 13,
  Waveshare e-Paper, SQLite, ruff code style, and Personal Use (Non-Commercial)
  license. Test added in `tests/test_packaging.py`.
- **2026-12-26 — Personal Use (Non-Commercial) license (uncommitted):** Replaced MIT in
  `LICENSE`, `pyproject.toml`, README badge/section with a Personal Use
  (Non-Commercial) license: free usage/modification/distribution for personal,
  non-commercial purposes only; commercial use prohibited without written permission.
  Release zip includes `LICENSE`; installer copies it to `/opt/memorias3/LICENSE`;
  `USER_GUIDE.md` has a License section. **230 tests pass**, lint clean.
- **2026-12-26 — badges generalized for any Pi / OS (uncommitted):** README badges
  updated to Raspberry Pi any model (including Zero) and Raspberry Pi OS
  (Debian-based); tests badge 230 passed; README/USER_GUIDE/DEVELOPMENT wording notes
  any Pi model incl. Pi Zero and Raspberry Pi OS (generic Debian also works).
- **2026-12-26 — List Photos responsive grid + 60/page (uncommitted):** List Photos grid
  now uses explicit responsive columns 3 (mobile) / 4 (>=576px) / 6 (>=992px); page size
  default and API max clamp both 60 (`DEFAULT_PHOTOS_PAGE_SIZE`/`MAX_PHOTOS_PAGE_SIZE`)
  with existing pagination controls. Docs/tests updated. **230 tests pass**, lint clean.
- **2026-12-26 — installer stops running service first (uncommitted):** `memorias3-installer`
  stops active `memorias3.service` before installation so GPIO/SPI pins are released
  before importing the Waveshare driver for verification (prevents `lgpio.error: 'GPIO
  busy'` during reinstall). Docs/tests updated.
- **2026-12-26 — fix Restart App sudo failure (uncommitted):** Removed
  `CapabilityBoundingSet=CAP_NET_BIND_SERVICE` from `deploy/memorias3.service` and the
  installer-generated unit. The bounding set blocked `sudo` from changing gid and
  initializing audit plugins (`sudo: unable to change to root gid`), breaking
  `memorias3 restart`/web Restart App. `AmbientCapabilities=CAP_NET_BIND_SERVICE` stays
  for port 80. **230 tests pass**, lint clean.
- **2026-12-26 — Status page 6 cards (uncommitted):** Status now shows six cards in
  responsive 3 (desktop `col-lg-4`) / 2 (tablet `col-md-6`) / 1 (mobile) layout ordered
  Slideshow, Photos, Uptime, Display, Sleep window, Photo history. Backend `/api/status`
  adds `uptime_seconds` from web/app start; history card shows loaded/limit or Disabled.
  Docs/tests updated.
- **2026-12-26 — remove stale port80 drop-in (uncommitted):** The Pi had a leftover
  `/etc/systemd/system/memorias3.service.d/port80.conf` from an earlier workaround that
  still set `CapabilityBoundingSet=CAP_NET_BIND_SERVICE`, re-breaking Restart App sudo
  even after the main unit fix. Installer and dev `install-service.sh` now remove that
  legacy drop-in before writing the unit; immediate Pi fix is to delete it and daemon-reload.
- **2026-12-26 — Current photo as first status card (uncommitted):** Merged the separate
  current-photo card into the first of six equal-height (`min-height: 108px`) status
  cards in 3/2/1 layout: Current photo (compact 92px thumbnail + name + id), Slideshow,
  Photos, Uptime, Display, Sleep window. Removed Photo history card. Docs/tests updated.
- **2026-12-26 — Trim current photo name in status card (uncommitted):** `.stat-card`
  now clips overflow and `#stat-current`/`#stat-current-id` force single-line ellipsis
  within the card width so long filenames never overflow the first card.
- **2026-12-26 — Tighter status cards + larger thumbnail (uncommitted):** Reduced
  `.stat-card` padding to `.65rem .75rem` (` .55rem .65rem` on mobile) and increased
  current-photo thumbnail from 60px to 72px; cards keep `min-height: 108px` equal height
  and name/id ellipsis trimming.
- **2026-12-26 — Equal status card padding + larger thumbnail (uncommitted):**
  `.stat-card` padding unified to `.6rem` all sides (`.5rem` mobile) and current-photo
  thumbnail increased to 80px; equal-height cards retained.
- **2026-12-26 — Trim long current photo names (uncommitted):** Added `trimImageName()`
  to cap displayed current filename at 24 chars (middle/end ellipsis preserving extension,
  full name in tooltip) and flex-basis-0 meta container plus CSS ellipsis; added test
  assertions.
- **2026-12-26 — Uptime formatting with years (uncommitted):** `formatUptime` now
  includes years (`1y 5d ...`) alongside days/hours/minutes and omits seconds whenever
  uptime is an hour or more; under an hour still shows seconds.
- **2026-12-26 — Preserve extension when trimming photo history/list names
  (uncommitted):** `trimImageName` uses `...` + extension with 24-char max (e.g.
  `32BB039C-3CE2-4CD0...png`); applied consistently to Status current photo, history
  captions, List Photos card titles, photo modal title/filename, upload previews and
  upload results; full names stay in title tooltips.
- **2026-12-26 — Current photo card opens details modal (uncommitted):** Current photo
  status card is clickable/keyboard accessible, fetches `/api/photos/<id>` and opens the
  shared photo-details modal with Show now disabled (`modalCurrentOnly`), while
  favorite/visibility actions remain available. Tests/docs updated.
- **2026-12-26 — Uniform tighter status padding + larger thumbnail (uncommitted):**
  `.stat-card` padding reduced equally on all sides to `.45rem` (`.4rem` mobile) and
  current-photo thumbnail increased to 92px to better fill the card height.
- **2026-12-26 — Reorder last status cards (uncommitted):** Final order is Current
  photo, Slideshow, Photos, Display, Sleep window, Uptime.
- **2026-12-28 — installer /etc/hosts hostname fix (uncommitted):** `memorias3-installer` ensures
  the current hostname resolves via `/etc/hosts` (`127.0.1.1 <hostname>`, replacing
  any stale `127.0.1.1` line) before any sudo steps, preventing
  `sudo: unable to resolve host <hostname>: Name or service not known` on fresh
  installs. Docs/tests updated.
- **2026-12-28 — avoid full Waveshare repo clone in installers (uncommitted):**
  `packaging/memorias3-installer` and `scripts/rpi/install-deps.sh` now download only the pinned
  `waveshare_epd` files (`__init__.py`, `epdconfig.py`, selected driver module) from
  `raw.githubusercontent.com/waveshareteam/e-Paper/<ref>/RaspberryPi_JetsonNano/python/lib/waveshare_epd`
  into `.deps/` instead of `pip install git+https://github.com/waveshare/e-Paper.git`,
  avoiding the huge silent `git clone -q` that stalled fresh installs. **230 tests
  pass**, lint clean.
- **2026-12-28 — app performance + installer UX (uncommitted):** App: `/api/status`
  counts via SQL `count_photos` (no full photo load), `/api/photos` filter/search/page
  via `list_photos_page` SQL LIMIT/OFFSET, favorites check via `has_visible_favorite`,
  one shared SQLite connection for status settings+counts, bounded image cache (128
  entries) + ETag/If-None-Match 304 + `Cache-Control: private, max-age=3600` for
  thumbnails/previews, JPEG no longer uses expensive `optimize=True`. Installer:
  styled colored progress-bar steps, fresh-install prompts for all config.ini values
  (display/color mode/web host/port/hostname/heartbeat/pin/photos/db path) with
  validation, writes config preserving comments, apt only when missing (no git),
  combined pip package install, SPI/group preflight. **231 tests pass**, lint clean.
- **2026-12-28 — installer prompts show defaults (uncommitted):** Custom display
  prompts default to epd7in3e/800/480; hostname prompt shows `[blank = auto:
  <hostname>.local]`; heartbeat prompt uses `[Y]` default; all config.ini prompts
  display their default values in brackets.
- **2026-12-28 — install cleanly on 32-bit Pi / no piwheels timeout (uncommitted):**
  Installer and `install-deps.sh` use `PIP_CONFIG_FILE=/dev/null` +
  `--index-url https://pypi.org/simple` for `qrcode` (avoids piwheels timeout warning)
  and install optional `pillow-heif`/`rawpy` with `--only-binary=:all:`, best-effort:
  unavailable platform/Python wheels are skipped with a clean message instead of
  failing; `install-deps` verification treats optional imports as optional.
- **2026-12-28 — install scripts folder (uncommitted):** Release zip now includes
  `scripts/memorias3-uploader`, `scripts/memorias3-uninstaller`; installer copies these plus
  `memorias3-installer`, `memorias3`, config template and docs into `/opt/memorias3/scripts/`
  (chmod +x). Installed `memorias3-installer` falls back to `/opt/memorias3/wheels/` for the
  wheel so it works as reinstall/repair; `memorias3-uploader` uses installed venv,
  `.deps` and `/opt/memorias3/config.ini` via `UKK_CONFIG`; `memorias3-uninstaller` delegates to
  `memorias3 uninstall`. Docs/tests updated.
- **2026-12-28 — scripts outside /opt (uncommitted):** Installed helper scripts moved
  to `/usr/local/bin/` (not `/opt`) with PATH commands
  `/usr/local/bin/memorias3-installer`, `memorias3-uploader`, `memorias3-uninstaller`;
  uninstall removes scripts/commands; installer cleans legacy `/opt/memorias3/scripts`.
  `memorias3-uploader` uses `MEMORIAS3_DIR` default `/opt/memorias3`; installed
  `memorias3-installer` finds wheel in `$INSTALL_DIR/wheels`.
- **2026-12-28 — rename installed scripts (uncommitted):** Installed scripts are now
  `/usr/local/bin/memorias3-installer`, `memorias3-uploader`, `memorias3-uninstaller`
  with PATH links `memorias3-installer`, `memorias3-uploader`, `memorias3-uninstaller`;
  release zip `scripts/` includes uploader/uninstaller; root `memorias3-installer` installs all three into `/usr/local/bin/`.
- **2026-12-28 — reinstall prompts use existing config defaults (uncommitted):**
  Installer reads all existing `config.ini` values and pre-fills them as prompt defaults
  (display menu choice derived from existing driver/size, color/web/heartbeat/pin/paths),
  pressing Enter keeps each existing value; writes changes into existing config
  preserving comments. Fresh install keeps standard defaults.
- **2026-12-28 — web footer version (uncommitted):** `/api/status` adds `version` from
  installed wheel metadata (`importlib.metadata`, fallback `__version__`); web UI
  footer renders `· Version <version>` via `renderFooterVersion`.
- **2026-12-28 — banner version last line (uncommitted):** `render_banner` draws a
  small regular-weight `Version <app_version>` line as the last text below the attribution
  lines (above bottom stripe), with attribution shifted up to make room; `app_version()`
  helper in package __init__ reads wheel metadata fallback `__version__`; web footer
  uses same helper. Tests updated. **232 tests pass**, lint clean.
- **2026-12-28 — uniform installer/uploader/uninstaller naming (uncommitted):**
  User-facing names are now consistently `memorias3-installer`, `memorias3-uploader`,
  `memorias3-uninstaller` (root release installer renamed `install.sh` -> `memorias3-installer`,
  source `packaging/memorias3-installer`), with PATH commands `memorias3-installer`,
  `memorias3-uploader`, `memorias3-uninstaller`; installed under
  `/usr/local/bin/`. Docs/release notes/tests updated.
- **2026-12-28 — 32-bit Pi HEIC/RAW wheel fallback (uncommitted):** Updated optional
  decoder pins to `pillow-heif==1.8.1` + `rawpy==0.28.0`; installer and `install-deps.sh`
  try PyPI wheel first then fallback to `https://www.piwheels.org/simple` (`--only-binary`,
  timeout 30/retries 2) which provides cp313 armv6l/armv7l wheels, so Pi Zero can
  convert HEIC/HEIF and RAW/DNG without source builds; still skips cleanly if unavailable.
- **2026-12-28 — require 64-bit Raspberry Pi OS (Pi Zero 2 W) (uncommitted):**
  Installer and `install-deps.sh` preflight reject non-`aarch64`/`arm64` architectures
  with a clear message requiring Raspberry Pi OS 64-bit (Pi Zero 2 W supported; 32-bit
  OS/Pi Zero 1 not supported). Removed piwheels 32-bit decoder fallback; optional
  decoder pins 1.8.1/0.28.0 install from PyPI aarch64 wheels. Docs/badges/tests updated.
- **2026-12-28 — bundle common Waveshare drivers offline (uncommitted):** Added
  `packaging/waveshare_epd/{__init__.py,epdconfig.py,epd7in3e.py,epd5in65f.py,epd7in5_V2.py,epd7in5b_V2.py,epd2in13_V3.py}`
  (pinned commit, MIT-licensed Waveshare files) to release zip; installer and
  `install-deps.sh` copy bundled driver when selected, else download with 20s timeout,
  3 retries and jsDelivr CDN fallback plus per-file progress, avoiding silent hangs.
- **2026-12-28 — fixed-screen TUI installer dashboard (uncommitted):** Interactive TTY
  uses ANSI fixed screen (`tui_draw`, `tui_clear`, trap `tui_cleanup`) with header,
  progress bar, step counter/label and one status line; noisy apt/pip/venv/verify/
  init/systemctl output redirected to temp log (`RUN_LOG`) and shown only on failure;
  non-TTY keeps linear progress output. Functionality/prompts/commands unchanged.
- **2026-12-28 — modern bordered TUI for installer/uninstaller/uploader (uncommitted):**
  Installer uses bordered dashboard with ASCII 20-char progress bar, step counter,
  one-line current status, live elapsed timer (background ticker + state file/lock),
  elapsed in final success/failure boxes, failure reason/log tail, and `Reboot now?
  [y/N]` prompt. Uninstaller (`memorias3 uninstall` / `memorias3-uninstaller`) uses
  bordered TUI steps + success/failure boxes and asks `Delete config, data, photos and
  logs as well? [y/N]` (default No retains); `--purge`/`--yes` preserved. Uploader CLI
  (`upload.py`) uses `_UploaderTui` bordered screen with file progress bar, current
  file, elapsed time, final summary/failure details; iterates via new optional
  `progress` callback on `PhotoUploader.upload_path/upload_directory`. Non-TTY output
  unchanged; **232 tests pass**, lint clean.
- **2026-12-28 — fix display-driver install/verification + command table
  (uncommitted):** `install_waveshare_driver` now installs Python deps before the
  driver, checks driver files (including empty/namespace dirs), copies/verifies bundled
  driver files into `.deps/waveshare_epd` and retains a copy in `wheels/waveshare_epd`
  so installed `memorias3-installer` repair works without the extracted bundle;
  downloads go to a temp dir first. Display verification catches import errors and
  prints a clean error (no traceback). Success screen now ends with an **Available
  commands** table (service start/stop/restart/status/logs/enable/disable, uploader,
  uninstaller, installer) plus reboot prompt. Docs/tests updated.
- **2026-12-28 — fix cwd-shadowing driver import check (uncommitted):**
  `waveshare_driver_ready` now runs from `$INSTALL_DIR` and verifies the imported
  module's real path is inside `$DEPS_DIR/waveshare_epd` (plus
  `PYTHONDONTWRITEBYTECODE=1`). Previously running the extracted installer from
  `/tmp/memorias3-installer` let Python import `waveshare_epd.epd7in3e` from the
  bundle in the current directory, falsely skipping driver installation and failing at
  Step 7 once cwd changed to `$INSTALL_DIR`.
- **2026-12-28 — driver install regression tests (uncommitted):** Added bash-level tests
  that run extracted installer driver functions against temp dirs: verify cwd bundle
  shadowing is rejected, bundled copy lands in `.deps` and `wheels` with `__init__`/
  `epdconfig`/driver files, and repair recovers from `wheels/waveshare_epd` when the
  bundle is gone. `install_driver_files` skips self-copy when source is already the
  retained wheels copy. **234 tests pass**, lint clean.
- **2026-12-28 — uploader OOM isolation, per-file errors, summary, path resolution
  (uncommitted):** Diagnosed Pi OOM-kill of uploader (dmesg: global OOM, python killed;
  repeated HEIC decodes with libheif/Pillow retaining memory, 415Mi RAM). Loader now
  rejects vertical photos before decoding (EXIF-aware) and avoids extra full-size RGB
  copies; `PhotoUploader` gained `isolate_files=True` (CLI sets it) running each file in
  a worker subprocess with 300s timeout, catching Worker kill/signal (SIGKILL/SEGV
  reported as possible out-of-memory), unexpected exceptions per file, continuing the
  batch. TUI/plain reports list all failed filenames after summary. Relative
  `photos_dir`/`db_path` in `UploadCommand` resolve from the config file's directory so
  `memorias3-uploader` from any cwd writes to `/opt/memorias3/photos` and
  `/opt/memorias3/data/ukukhumbula.db`. Verified on Pi: 4x 18MP HEIC + JPEGs + corrupt
  file processed from `/tmp` wrote to config-dir `/photos`, failed corrupted file and
  continued. **239 tests pass**, lint clean.
- **2026-12-28 — interactive uploader wizard + modes (uncommitted):** Running
  `memorias3-uploader` with no path in a terminal opens `_UploaderTui.setup_screen` and
  prompts for input path, recursive subfolders (directories), mode (Append / Overwrite
  / Fresh), and brightness/contrast/sharpness/saturation; shows resolved Output folder
  and Display in setup, upload header, and final summary. `--fresh` / Fresh mode
  (`reset_photo_library`) removes all files in `photos_dir` and all DB `photos` rows
  (resets photo ID sequence, preserves `settings`) after confirmation; cancelling keeps
  existing data. TUI header/final summary show Output, Display, Mode. Docs updated
  everywhere. **243 tests pass**, lint clean.
- **2026-12-28 — sync web uploader options + show all TUI inputs (uncommitted):**
  Upload TUI header/final summary now also displays Recursive and Brightness/Contrast/
  Sharpness/Saturation values (plus plain output lines). Web Upload Photos card synced
  with CLI: Output folder displayed from `/api/status.photos_dir`; four adjustment
  sliders; Upload mode radio group Append (default) / Overwrite / Fresh start; fresh
  confirmation modal calls `POST /api/library/reset` once before batch to clear all
  photo files + DB rows (keeps settings, clears image cache/history); progress summary
  counts uploaded/skipped/failed. `test_config` shipped-config assertion allows local
  user port edits (checks valid range + default `WebConfig().port == 80`). Docs updated
  everywhere. **244 tests pass**, lint clean.
- **2026-12-28 — installer sudo pre-auth + keepalive (uncommitted):** Installer now
  runs `sudo -v` before enabling the fixed-screen TUI (visible password prompt) and a
  background keepalive refreshes the sudo timestamp during long installs; fixes hang at
  Step 3 `sudo mkdir -p /opt/memorias3` with a hidden password prompt. **244 tests
  pass**, lint clean.
- **2026-12-28 — stabilize installer TUI final page (uncommitted):** `tui_stop_ticker`
  now confirms the ticker process exited (TERM, wait loop, KILL fallback), removes any
  stale ticker lock, and `tui_ticker` re-checks its timer flag immediately after sleeping
  before rendering. Final page acquires the TUI render lock after stopping the ticker
  and holds it through the summary/reboot prompt, preventing any concurrent ticker or
  draw from interleaving with the success box/commands table. **244 tests pass**, lint
  clean.
- **2026-12-28 — widen TUI boxes to 120 columns (uncommitted):** Installer,
  uninstaller (`packaging/memorias3`), and uploader (`_UploaderTui`) box widths
  increased from 66 content / 70 total to 116 content / 120 total columns. **244
  tests pass**, lint clean.
- **2026-12-28 — E6 photo quality pipeline (uncommitted):** Researched Waveshare
  7.3 HAT (E) manual/color sheets + external E6 converter; EPD7IN3E is E Ink Spectra 6
  (6 colors), correct sheet is `6-color.act` (black, white, yellow, red, blue, green),
  not 7-color `N-color.act`. Added `epaper.py` with exact 6-color.act palette,
  ICC (Display P3)→sRGB, Atkinson (default, forward-only cleaner) / Floyd–Steinberg
  (manual) / none dithering, tuned hue distance; uploader now detects `epd7in3e` as
  `DisplayFormat.COLOR6`, applies default photo enhancements brightness 1.0/contrast
  1.2/sharpness 1.3/saturation 1.3 (user's earlier code had sharpness missing), saves
  exact-palette **24-bit RGB BMP** files (no double-dither in driver), CLI/Web/TUI
  defaults + `--dither`/select synced; added numpy>=1.24 dependency (Pi already apt
  python3-numpy). Verified local sample BMPs 800x480x24 with exactly 6 palette colors;
  tests **248 pass**, lint clean.
- **2026-12-28 — generic display adaptation (uncommitted):** Added `panel.py`
  inspecting any configured/custom driver source for palette (`putpalette`), two-plane
  BWR, gray4, mono conversion; uploader now auto-selects MONO (epd7in5_V2, epd2in13_V3),
  BWR (epd7in5b_V2), COLOR6 (epd7in3e), COLOR7 (epd5in65f), generic PALETTE for other
  palette drivers, RGB fallback. Installer/config still only asks display
  driver/size/color_mode (no redundant palette prompt); tested all bundled panels +
  custom fake drivers. **254 tests pass**, lint clean.
- **2026-12-28 — all bundled displays verified through uploader (uncommitted):**
  Integration test covers all five installer-menu panels end-to-end through
  `PhotoUploader` (epd7in3e->COLOR6 6-color BMP, epd5in65f->COLOR7 7-color BMP,
  epd7in5_V2/epd2in13_V3->MONO 1-bit BMP, epd7in5b_V2->BWR 3-color BMP), each valid
  24-bit BMP at configured dimensions with exact palette colors. **254 tests pass**,
  lint clean.
- **2026-12-28 — calibrated panel palettes for dithering (committed 785f726):** Added
  measured-appearance target palettes (`E6_CALIBRATED_PALETTE` from
  epdoptimize `aitjcize-spectra6`; `ACEP_CALIBRATED_PALETTE` from `acep`) used for
  dithering/matching while exporting pure device palette colors for BMP/driver
  (`quantize_to_device_palette`). Fixes washed/inaccurate colors caused by dithering
  against ideal RGB rather than actual muted e-ink colors. **254 tests pass**, lint
  clean.
- **2026-12-28 — uploader/web interruption + 1.0 defaults (uncommitted):** All
  brightness/contrast/sharpness/saturation defaults are 1.0 in CLI, wizard, Web UI and
  server. CLI handles SIGINT/SIGTERM via shared stop event: worker subprocess is
  terminated/waited, already-completed files kept, `UploadReport(cancelled=True)`,
  interrupted TUI/plain summary, exit code 0. TUI cancelled screen uses yellow warning.
  Web UI adds **Cancel upload** button (AbortController aborts current request, stops
  loop, keeps completed files/selection, resets buttons); server write path ignores
  BrokenPipe/ConnectionReset from cancelled browser requests. **254 tests pass**, lint
  clean.
- **2026-12-28 — uploader matches ImageProcessor (JPEG), zero defaults, CI fix
  (uncommitted):** Reworked `uploader.py`/`upload.py`/`web_server.py`/`web_ui.html` to
  match the original Memorias ImageProcessor: center-crop/resize to panel, enhancements
  in saturation→brightness→contrast (optional sharpness) order, skip too-small photos,
  write full-colour **JPEG** `.jpg` files (no upload-time palette/dither/BMP); display
  driver applies panel palette at display time. All adjustment defaults are 0.0
  (0 = unchanged; Pillow factor 1 + offset); CLI/wizard/TUI/Web sliders and docs
  updated, dither controls removed from upload UI/CLI. Fixed CI flake: `cli.py` signal
  handler no longer logs (avoids logging-lock deadlock) and logs received signal after
  cleanup; fixed ruff SIM105 in upload/web. **255 tests pass**, lint clean.
- **2026-12-28 — HEIC upload preview placeholder (uncommitted):** Web upload selected-file
  previews now only use browser `blob:` thumbnails for browser-decodable formats
  (jpg/jpeg/png/webp/gif/bmp/avif); HEIC/HEIF/RAW/TIFF and failed image loads show a
  Font Awesome placeholder icon with `alt=""`, so the filename no longer renders twice
  as broken-image alt text + caption. Upload result thumbnails still use the converted
  server JPEG.
- **2026-12-28 — adjustment factors back to 1.0 / one decimal (uncommitted):**
  Brightness/contrast/sharpness/saturation are Pillow ImageEnhance factors directly,
  default `1.0` (1.0 = unchanged, 1.1 = +10%, 0.9 = -10%; validation finite >= 0),
  displayed with one decimal in CLI help/wizard/TUI/plain output and Web UI sliders
  (min 0, max 2, step 0.1, value 1, labels 1.0). Docs/tests updated. **255 tests pass**,
  lint clean.
- **2026-12-28 — adjustment factors allow two decimals (uncommitted):** Defaults and
  display values now use two decimals (`1.00`) in CLI help/wizard/TUI/plain output and
  Web UI sliders (min 0, max 2, step 0.01, value 1, labels 1.00, JS toFixed(2));
  inputs like `1.05` / `0.95` are supported. **255 tests pass**, lint clean.
- **2026-12-28 — fix modal buttons stuck disabled (uncommitted):** Photos page now
  refreshes `/api/status` every 3 s (alongside `refreshPhotoLive`) and refreshes status
  whenever the photo modal opens, so stale `phase: loading` no longer keeps all modal
  buttons (Show now, favorite, visibility) disabled until a hard refresh. **255 tests
  pass**, lint clean.
- **2026-12-28 — fix stale thumbnails/previews after Fresh upload (uncommitted):**
  Thumbnail/preview responses now use `Cache-Control: private, no-cache` (keeping
  ETag/If-None-Match 304 and the server-side bounded image cache) instead of
  `max-age=3600`. Fresh uploads reset photo ids to 1, so browsers could reuse a
  previously cached `/api/photos/1/thumbnail` or `/preview` for an hour, making the
  list thumbnail differ from the new actual photo/modal preview. Now browsers
  revalidate every image request (fast 304 when unchanged; new bytes when the file
  changes via Fresh or Overwrite). Regression test covers reset + new blue photo id=1
  with old ETag returning new thumbnail bytes. **255 tests pass**, lint clean.
- **2026-12-28 — CLI/web upload parity (uncommitted):** Web uploads now run each file
  through the same isolated worker subprocess/timeout/OOM error path as the CLI
  (`PhotoUploader` refactored into shared `_run_worker`/`_worker_outcome`, new
  `_upload_bytes_isolated`), and `/api/upload` accepts `fresh=1` resetting the library
  once via shared `_reset_photo_library` (clears files/rows/image cache/history). The
  web UI still resets once per Fresh batch through `/api/library/reset`; both paths
  share the same converter, defaults (1.00), skip rules, naming/overwrite, DB
  registration, and cancellation behavior. Docs updated. **255 tests pass**, lint clean.
- **2026-12-28 — photo history opens detail modal (uncommitted):** Clicking/keyboard
  activating a history thumbnail now opens the same photo-details modal as List Photos
  (Show now, Favorite, Visibility) after fetching `/api/photos/<id>` instead of
  immediately calling `show_history`; current photo's Show now is disabled via
  `modalPhotoId`/`modalShowingCurrent` (also any modal opened for currently displayed
  photo). Docs/tests updated. **255 tests pass**, lint clean.
- **2026-12-28 — recommended upload defaults (uncommitted):** All uploaders now default
  to Brightness `1.10`, Contrast `1.20`, Sharpness `1.30`, Saturation `1.30` (CLI
  parser/wizard/TUI, `ImageAdjustments`, Web UI sliders, Web server defaults) while
  still allowing two-decimal factors and `1.00` = unchanged. Docs/tests updated.
  **255 tests pass**, lint clean.
- **2026-12-30 — physical photo delete + toast/modal polish (uncommitted):** Added
  `delete_photo()` in `photo_library.py` (unlink photo file then delete SQLite row;
  missing file still removes row, unlink failure leaves row), `PhotoHistory.remove()`
  (drops entries preserving cursor), and `DELETE /api/photos/<id>` (physical delete,
  cache/history cleanup, clears current display reference if deleted). Photo modal has
  Bootstrap **Delete photo** button + confirmation modal (`#delete-photo-modal`,
  `#btn-confirm-delete-photo`), refreshes list/status after delete. Toast container
  moved top-right below navbar (`top: 4rem`) and `toast()` now applies Bootstrap status
  colours (success/error/warning/info; legacy bool still supported). Tests/docs updated.
  **257 tests pass**, lint clean.
