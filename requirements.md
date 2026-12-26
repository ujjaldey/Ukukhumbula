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
| R-DEV-9 | Keep `README.md` and `llms.txt` consistent with actual commands and behaviour. **Always update the instructions in `README.md`** whenever setup, dependencies, install steps, commands, display hardware or configuration change. | ✅ (ongoing rule) |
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
| R-EINK-8 | **Configurable display selection (any Waveshare e-Paper panel):** `config.ini` `[display]` holds `driver` (module name under `waveshare_epd`, default dev panel `epd5in65f`), `width`, `height`; `--config PATH` / `UKK_CONFIG` override the path. `config.py` loads/validates it, the app logs the selected display at startup, `make install-deps` reads it (skips the download if that driver is already in `.deps/`, otherwise fetches the pinned Waveshare library; verifies the `EPD` class and that `EPD_WIDTH`×`EPD_HEIGHT` match `width`×`height`), and `make doctor` validates the selected display + driver. After switching panels the user edits `config.ini` and re-runs `make install-deps` (re-running the installer is expected/okay). | ✅ verified 2026-12-26 |
| R-EINK-9 | **Banner screen on run:** on app start, show a centred single-column banner for a configurable `banner_seconds` (config.ini `[display]`, code default 5, current config 10 intentionally, must be > 0) and then clean up. Order: (1) header **"Memorias 3"** at top — largest text, **Alkatra** variable font weight 700, capped to 82% panel width (~95 px at 600×448), with padding below the top stripe (centre at 25% panel height); (2) sample **QR code** centred and placed low (top at 50% panel height; placeholder `QR_SAMPLE_DATA = https://example.com/ukukhumbula`, real link TBD); (3) attribution lines near the bottom — **"Project Ukukhumbula"** Alkatra weight 500, no italic (~19 px) and **"Designed and Built by **Ujjal Dey**."** with Ujjal Dey weight 700, rest 500, smaller (~14 px, ~74% of line 1); **no date/time**. 7-colour stripes top/bottom. **Single font only: `Alkatra.ttf` (+ `Alkatra-OFL.txt`)** under `assets/fonts/` — no other font families; Pi has no system fonts. | ✅ verified 2026-12-26 (preview + 51 tests; Alkatra-only banner ran on Pi exit 0; final +1 size-step tweak covered by tests + preview) |
| R-EINK-10 | **Display lifecycle & clean exit:** on start initialize/reset the panel and clear the screen before showing the banner; after the banner duration clear the screen to white and put the panel to deep sleep; on SIGINT/SIGTERM interrupt the wait immediately, clear + deep sleep, log the interruption, exit cleanly with code 0 (no traceback, no leftover process); on errors always clean up in `finally`; `close()` is idempotent. `--simulate` (used by `make run-local`) runs the same lifecycle with a simulated display (no SPI/GPIO). | ✅ verified 2026-12-26 (tests + Pi run exit 0) |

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

### 6.2 Open questions — confirm before implementing app behaviour

- ❓ **Image source:** where images come from and how they get to the Pi (local folder
  synced over rsync, URL download, phone/cloud upload, etc.).
- ❓ **When to refresh:** fixed interval (must respect ≥ 180 s and at least once/24 h),
  time of day, manual trigger, button, remote command, or a mix.
- ❓ **Image selection:** order (sequential, random, favourites/curated list) and
  whether position must persist across restarts.
- ❓ **Image processing details:** crop/fill vs. letterbox, rotation, handling of photo
  orientation/EXIF, border colour.
- ❓ **How it runs:** manually via `make run`, as a systemd service/timer at boot, or
  both.
- ❓ **Control/monitoring:** any web page, API, buttons, or specific logging needs.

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
  height; `QR_SAMPLE_DATA` placeholder, real link TBD); 7-colour palette; **single font
  only: Alkatra.ttf + Alkatra-OFL.txt** under `assets/fonts/` — no Montserrat or other
  font families (never rely on system fonts). `banner_seconds` in `config.ini` `[display]`
  (code default 5, current config.ini 10 intentionally, > 0; don't hardcode its current
  value in tests). The display must always be cleared and put to deep sleep on start,
  finish, interruption and error; SIGINT/SIGTERM must exit cleanly with code 0.
- **Python & dependency bounds:** keep code Python 3.9+ compatible (`requires-python =
  ">=3.9"`); remote Pi runs Python 3.13.5. Bounded dependencies: `pillow>=10`,
  `qrcode>=8.0,<8.3` (8.3+ requires Python 3.10); Pi installer pins `qrcode==8.2` and
  the Waveshare library commit in `.deps/`. Update `scripts/rpi/install-deps.sh` and
  docs whenever dependencies change; never `sudo pip install` into system Python.
- Display choice is configuration (`config.ini` `[display]`), never hardcoded in app
  code; after switching panels re-run `make install-deps` and `make doctor`.
- **Git:** never commit unless the user explicitly asks — ask the user before every
  commit. Push to `origin` only after a finished feature/milestone or on explicit
  request.
- **Docs:** always keep the setup/usage instructions in `README.md` current (plus
  `AGENTS.md`, `requirements.md`, `llms.txt`) whenever commands, dependencies, display
  hardware/behaviour or configuration change.
- Keep Pi-only dependencies out of the local venv so local tests stay portable. On
  the Pi use `python3` with apt system packages + project-local `.deps/` (never
  `sudo pip install` into the system Python or commit `.deps/`).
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
