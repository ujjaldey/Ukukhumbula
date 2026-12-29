# UKUKHUMBULA — Development guide

Developer workflow for coding on the MacBook, syncing over SSH and testing/running on
the Raspberry Pi. **For end-user setup directly on a Raspberry Pi (installation,
sample photos, running the app, settings), see [`README.md`](README.md).**

- **Requirements (up to date):** [`requirements.md`](requirements.md)
- **Guide for OpenCode / contributors:** [`AGENTS.md`](AGENTS.md)
- **User setup on the Pi:** [`README.md`](README.md)

## What it does right now

`make run` copies the project to the Pi over SSH, runs `python -m ukukhumbula` with
the Pi's own Python, shows a **banner** on the e-ink display (when enabled in the DB
settings), cleans the panel up, then starts a **photo slideshow** from the `photos/`
folder using a local SQLite photo library (`data/ukukhumbula.db`, created on first
run). The slideshow keeps running until interrupted (`SIGINT`/`SIGTERM`), then puts
the panel into deep sleep quickly (no slow full clear) and exits cleanly; the next
run clears/overwrites the screen.

A fresh installation has **no photos**: `photos/` is created empty and the DB `photos`
table starts empty. When the app starts with no photos, after the banner (if enabled)
it displays a **"No photos found" / "Add photos to get started"** message screen for 30
seconds, then clears the screen, deep-sleeps the panel and exits cleanly. Everything a
user may tune (slideshow interval, banner duration, banner on/off) lives in the SQLite
`settings` table — see [Slideshow & photo library](#slideshow--photo-library).

For local development/testing, sample photos may be kept in the ignored `photos/`
folder (not committed; `photos/` is excluded from rsync so each device keeps its own
photos).

Banner layout — everything is centred in one column, in order:

1. **“Memorias 3”** — largest headline in **Alkatra** (variable bold weight, capped
   to 82% of panel width, ~95 px at 600×448) with padding above/below
2. Sample **QR code** — centred, placed low on the panel (opens the built-in web UI URL from `[web] hostname/port`; default `http://<system-hostname>.local/` (port 80))
3. Attribution lines at the bottom: **“Project Ukukhumbula”** and
   **“Designed and Built by **Ujjal Dey**.”** (“Ujjal Dey” bold) — smaller text
   (about 19 px / 14 px at 600×448), no italic, no date/time
4. Last line: small regular-weight version label **`Version <version>`** below attribution
   (above bottom stripe)

The banner duration (`banner_seconds`, default 5 s) and whether it is shown at all
(`show_banner`, seeded **false for now** though intended default is true) are DB
settings; it is not configured in `config.ini`.

7-colour palette stripes frame the top and bottom; the app uses a single bundled OFL
font — `assets/fonts/Alkatra.ttf` (+ `Alkatra-OFL.txt`).

Logs stream to the laptop and the running log:

```text
2026-12-26T10:00:00.000Z INFO     ukukhumbula [12345] app:run:43 - Hello, World!
2026-12-26T10:00:00.000Z INFO     ukukhumbula [12345] app:run:44 - from host=<pi-hostname> machine=aarch64 python=3.13.5 executable=<RPI_DIR>/.venv/bin/python
2026-12-26T10:00:00.000Z INFO     ukukhumbula [12345] app:run:44 - display=epd5in65f size=600x448 color_mode=auto
2026-12-26T10:00:00.000Z INFO     ukukhumbula [12345] app:run:49 - slideshow: photos_dir=photos db_path=data/ukukhumbula.db
2026-12-26T10:00:00.000Z INFO     ukukhumbula [12345] banner:show_banner:242 - banner: showing for 10s on epd5in65f
2026-12-26T10:00:10.000Z INFO     ukukhumbula [12345] banner:show_banner:247 - banner: done; cleaning up display
2026-12-26T10:00:10.000Z INFO     ukukhumbula.slideshow [12345] slideshow:run_slideshow:95 - slideshow: showing sunset_beach.png (id=3, display_count=1, interval=1 min)
```

(Real values are filled in at runtime; your Pi's connection details stay in the local,
git-ignored `deploy.conf`.) The same lines are also written to the running log file
(`logs/ukukhumbula.log`) — see [Logging](#logging).

On start the panel is reset/initialized and cleared; after the banner duration (if
enabled) the banner cleans up and the slideshow starts (picked photo shown; the panel
is then put to deep sleep keeping the image until the next interval). On
**SIGINT/SIGTERM** the wait is interrupted immediately, then the panel is woken,
cleared and put into deep sleep; on any error the screen is also cleared and put into
deep sleep before exiting cleanly (exit code 0 on interruption). See
[Banner screen](#banner-screen) and
[Slideshow & photo library](#slideshow--photo-library). `make run-local` runs the same
flow with a simulated display (no hardware access).

## How it works

```text
   Your laptop (source of truth)                 Headless Raspberry Pi
┌────────────────────────────────┐            ┌──────────────────────────────────────┐
│  src/ukukhumbula/*.py  tests/  │            │  <RPI_DIR> on the Pi                 │
│  Makefile  scripts/  deploy/   │  rsync -az │    src/  scripts/  deploy/           │
│                                │ ─────────► │    .venv/bin/python (Pi's venv)      │
│  make run / debug / test       │            │           │                          │
│        │  ssh                   │            │           ▼                          │
│        └────────────────────────┼──────────► │  scripts/rpi/run.sh                  │
│                                │  stdout    │    └─ python -m ukukhumbula          │
│  logs appear here  ◄────────────┼────────────│          └─ logs Hello, World! + info │
└────────────────────────────────┘  / stderr  └──────────────────────────────────────┘
```

- `scripts/deploy.sh` rsyncs the project to the Pi (changed files only; excludes `photos/` and `data/`) and prepares
  the virtualenv on the Pi.
- `scripts/remote.sh` is the laptop-side runner (`run`, `script`, `python`, `debug`,
  `logs`, `service-install`, `ssh`, ...).
- `scripts/rpi/*.sh` are the small scripts that run on the Pi itself.
- `scripts/doctor.sh` checks tools, `deploy.conf`, SSH, the Pi's Python and more.

## Requirements

- **Laptop:** `bash`, `ssh`, `rsync`, `make`, `git`, and [`uv`](https://docs.astral.sh/uv/).
- **Pi:** 64-bit Raspberry Pi (including Pi Zero 2 W) on the same network, running
  Raspberry Pi OS 64-bit (aarch64; generic 64-bit Debian works too) with
  SSH key login, `rsync`, and Python 3.9+ (current Pi: Raspberry Pi 4 Model B Rev 1.4,
  Debian 13 trixie, aarch64, Python 3.13.5, SPI enabled).
- **Optional:** `debugpy` on the Pi for `make debug`, passwordless `sudo` for
  `make service-install`.

## Display & dependencies (Waveshare 5.65inch e-Paper Module (F))

Confirmed target panel: **Waveshare 5.65inch e-Paper Module (F)** — 600×448 px,
7 colours (black, white, green, blue, red, yellow, orange), SPI interface, refresh
time < 35 s. Waveshare Python driver: `waveshare_epd.epd5in65f` (`EPD` with
`init()`, `Clear()`, `getbuffer(image)`, `display(buffer)`, `sleep()`).

### Selecting the display (any Waveshare e-Paper panel)

The panel is configured in **`config.ini`** at the project root:

```ini
[display]
# Waveshare driver module under `waveshare_epd` (e.g. epd7in3e, epd5in65f, epd7in5_V2)
driver = epd7in3e
# Panel resolution in pixels (from the Waveshare wiki / driver)
width = 800
height = 480
# How images are prepared for this panel (see "Colour handling" below):
# auto | mono | bwr | color | gray4
color_mode = auto

[slideshow]
# Folder holding your photos; created empty by install/first run (no sample photos)
# — `photos/` is git-ignored (dev/test sample files stay local, never committed).
photos_dir = photos
# SQLite database for photo metadata + settings (created on first run; git-ignored).
db_path = data/ukukhumbula.db
```

- The default development panel is **`epd7in3e`**, 800×480 (6-colour E Ink Spectra 6 / E6).
- `config.ini` holds only app-level configuration. Everything a user may change at
  runtime lives in the SQLite `settings` table: `interval_minutes`, `banner_seconds`
  and `show_banner` (see [Slideshow & photo library](#slideshow--photo-library)).
- To use any other Waveshare e-Paper panel, set `driver` to its module name under
  `waveshare_epd`, set `width`/`height` to the panel's resolution and optionally
  `color_mode`, then run `make install-deps` again. The installer reads `config.ini`,
  checks whether that driver is already installed in `.deps/` (skips the download if
  so, otherwise fetches the pinned Waveshare library), and verifies that the driver
  module exists and its resolution (`EPD_WIDTH`×`EPD_HEIGHT`) matches `width`×`height`.
  Re-running the installer after switching the display is expected.
- The app loads `config.ini` at startup and logs the selected panel
  (`display=<driver> size=<width>x<height> color_mode=<mode>`). Use `--config PATH` or
  `UKK_CONFIG=/path/config.ini` to point to a different config file. `--simulate` uses
  a simulated display (no SPI/GPIO) for development on the laptop.
- `make doctor` also validates the selected display config and driver on the Pi.

Wiring (plug the HAT onto the 40-pin header, or use an 8-pin cable):

| e-Paper | Raspberry Pi | Header pin |
| --- | --- | --- |
| VCC | 3.3 V / 5 V | — |
| GND | GND | — |
| DIN | MOSI | 19 |
| CLK | SCLK | 23 |
| CS | CE0 | 24 |
| DC | GPIO25 | 22 |
| RST | GPIO17 | 11 |
| BUSY | GPIO24 | 18 |

**Enable SPI once** on the Pi (`sudo raspi-config` → *Interface Options* → *SPI* →
*Yes*, then reboot). Confirm `/dev/spidev0.0` exists.

**Install the dependencies from your laptop:**

```bash
make install-deps
```

This runs `scripts/rpi/install-deps.sh` on the Pi (using the Pi's `python3`):

- reads the selected display from `config.ini` (`[display] driver`, `width`, `height`);
- checks/installs the apt packages `python3-pil`, `python3-numpy`, `python3-spidev`,
  `python3-gpiozero` (plus `python3-pip` and `git` if missing) — sudo is only needed
  if something is missing;
- checks that `/dev/spidev0.0` exists and the login user is in the `spi` and `gpio`
  groups;
- skips the download if the selected driver is already in `.deps/`; otherwise
  installs the official Waveshare e-Paper library, pinned to commit
  `d28b3c4cfc78eef1c6cd6e6e3013654e449d2864`, into the project-local `.deps/` folder
  with `pip --target --no-deps --no-cache-dir` (no sudo, no system Python pollution);
- verifies the selected driver module, its `EPD` class and that its resolution matches
  `width`×`height` in `config.ini` (the `.deps/` library includes every Waveshare
  panel driver at that commit);
- installs `qrcode==8.2` into `.deps/` if `qrcode` is not already importable (used for
  the banner's QR code; Python 3.9+ compatible — qrcode 8.3+ requires Python 3.10);
- **initializes an empty photo library** (`python -m ukukhumbula.init_library
  --config config.ini`): creates the `photos/` folder empty, creates
  `data/ukukhumbula.db` with the `photos` + `settings` tables and inserts default
  settings — **no photos and no sample images**. Re-running is safe and idempotent;
  existing photos, metadata and settings are preserved.

It is clean and idempotent — safe to re-run. `scripts/rpi/env.sh` puts `src/` and
`.deps/` on `PYTHONPATH` for all Pi-side scripts, and `.deps/` is git-ignored and
excluded from rsync. Check everything with `make doctor` or:

```bash
make python ARGS="-c 'from waveshare_epd import epd5in65f; print(epd5in65f.EPD_WIDTH, epd5in65f.EPD_HEIGHT)'"
```

**Panel care (from the Waveshare manual):** put the panel to deep sleep after every
refresh, clear on first/wake refresh, wait for the refresh to finish before sleeping,
keep refresh intervals ≥ 180 s and refresh at least once every 24 h; operating
temperature 15–35 °C.

_Status:_ hardware, configurable display selection, dependencies, the **banner
screen** (including QR placeholder and fonts) and the **slideshow + SQLite photo
library** are implemented. The banner was verified on the Pi earlier (2026-12-26);
the slideshow/library/no-photos/uploader changes are covered by 202 local tests and still
need a final Pi run. Remaining open product questions (e.g. service mode) are in
[`requirements.md`](requirements.md).

## Getting started

**1. Configure the Pi connection (once).** `deploy.conf` is git-ignored, so your host,
user and paths stay local and are never committed. A working one already exists in
this checkout; the template is `deploy.conf.example`:

```bash
cp deploy.conf.example deploy.conf   # only if deploy.conf does not exist yet
$EDITOR deploy.conf
```

| Setting | Meaning | Example |
| --- | --- | --- |
| `RPI_HOST` | Hostname, IP, or SSH config alias | `raspberrypi.local` |
| `RPI_USER` | Login user on the Pi | `pi` |
| `RPI_PORT` | SSH port | `22` |
| `RPI_DIR` | Project folder on the Pi (relative to home, or absolute) | `/home/pi/ukukhumbula` |

Real values belong only in `deploy.conf` (git-ignored) — never put them in tracked
docs, code, or commits.

**2. Local checks.**

```bash
make install    # uv sync --extra dev (Pillow, qrcode, pytest, ruff)
make doctor     # checks tools, deploy.conf, SSH, Pi Python, debugpy, sudo, service
make test       # pytest locally, no Pi needed
make lint       # ruff check + format check
```

**3. Run on the Pi.**

```bash
make run                       # sync + logs "Hello, World!" from the Pi
make run ARGS="--name Pi"      # "Hello, Pi!"
make run-local                 # same app on the Mac (no SSH)
```

## Commands

Run from the project folder. `make help` lists everything.

| Command | What it does |
| --- | --- |
| `make run [ARGS=...]` | Sync to the Pi, then show the banner (if enabled) and run the photo slideshow there |
| `make run-local [ARGS=...]` | Run on the laptop with a simulated display (logs banner/slideshow lifecycle, no hardware) |
| `make run-remote [ARGS=...]` | Run the already-deployed code on the Pi (no sync) |
| `make deploy` | Sync code to the Pi over SSH and prepare its virtualenv |
| `make script ARGS="path.py"` | Run a project `.py` file on the Pi (no sync) |
| `make python ARGS="--version"` | Run the Pi's Python directly |
| `make debug [ARGS=...]` | Sync, start the app under debugpy on the Pi, wait for a debugger |
| `make debug-script ARGS="path.py"` | Same, for any `.py` file in the project |
| `make install-deps` | Sync to the Pi and install e-Paper system packages + Waveshare driver + qrcode (`.deps/`) |
| `make doctor` | Check tools, config, SSH, Pi Python, Pillow/numpy/spidev/gpiozero/qrcode, Waveshare driver, SPI, debugpy, sudo, service |
| `make test` / `make lint` / `make format` | Local pytest / ruff check + format check / auto-format |
| `make service-install` | Sync, install or update the systemd unit, enable at boot, restart |
| `make logs` / `make status` / `make restart` / `make stop` | Service management on the Pi |
| `./scripts/remote.sh ssh "<cmd>"` | Any shell command on the Pi |

### When does my code get copied to the Pi?

Saving a file does not sync anything by itself:

| Command | Syncs first? | Then |
| --- | --- | --- |
| `make run`, `make debug`, `make debug-script` | yes | runs on the Pi in the foreground |
| `make service-install` | yes | installs/restarts the service with the new code |
| `make deploy` | yes | only syncs and prepares the venv |
| `make run-remote`, `make script`, `make python` | no | runs whatever was last synced |
| `make logs`, `status`, `restart`, `stop` | no | service management only |

rsync mirrors the project, so files deleted or renamed on the laptop are removed on
the Pi too. Not copied: `.venv/`, `.deps/`, `__pycache__/`, `.git/`, `.github/`,
`.idea/`, `tests/`, caches, `deploy.conf`, `.env*`, `.DS_Store`, `logs/` and `data/`
(so the Pi keeps its installed driver deps, its own running log and its SQLite
database/library state).

## Logging

- Every run logs to the console (stderr) **and** to the running file
  `logs/ukukhumbula.log` (inside the project directory on whichever machine ran it).
- **Log format** (identical for console and file, via one shared `IsoUtcFormatter`):

  ```text
  <ISO-8601 UTC timestamp with ms> <LEVEL:8> <logger> [<pid>] <module>:<function>:<line> - <message>
  ```

  Example: `2026-12-26T10:00:00.000Z INFO     ukukhumbula [12345] app:run:27 - Hello, World!`
  Timestamps are UTC (`Z`), messages use lazy `%s` formatting, and each line carries
  the source location so problems are easy to trace.
- The file **rotates at local midnight** to `ukukhumbula.log.YYYY-MM-DD`, and only the
  last **7 days** are kept (today's file + 6 daily backups). Rotated files older than
  7 days are pruned automatically on startup, so old logs are deleted without manual
  cleanup.
- Change the location with `--log-file PATH`, `UKK_LOG_FILE=/path/to/file.log`, or
  `UKK_LOG_DIR=/path/to/dir` (default `logs/`).
- `logs/` is **git-ignored and never committed**, and it is excluded from rsync so the
  Pi keeps its own logs across deploys. Logs can contain local hostnames and paths —
  don't paste raw logs into tracked docs.
- With systemd (`make service-install`), output also reaches the Pi's `journalctl`
  (journald keeps its own retention).

## Banner screen

On app start, if DB setting `show_banner` is true, the app shows a banner on the
e-ink panel for `banner_seconds` (DB `settings` table; default 5 s, must be > 0),
cleans up, then starts the slideshow. **Current first-run seed sets `show_banner`
to false for now** (the intended seed is true); change it in the DB to re-enable the
banner. The layout is a **single centred column** in this order:

1. **Header — “Memorias 3”:** the largest text, **Alkatra** variable font at weight 700,
   auto-fitted to at most 82% of the panel width (about 95 px on 600×448), positioned
   with comfortable padding below the top stripe (centred at ~25% of panel height)
2. **QR code** — centred and placed low on the panel (top at ~50% of panel height;
   dynamically encodes `config.web.base_url()` from `[web] hostname/port`, computed in
   `src/ukukhumbula/config.py` and passed by `app.py`; not hardcoded)
3. **Attribution lines near the bottom** (just above the bottom stripe), all in Alkatra:
   - line 1: **“Project Ukukhumbula”** — Alkatra weight 500 (~19 px on 600×448)
   - line 2: **“Designed and Built by **Ujjal Dey**.”** — “Ujjal Dey” in Alkatra
     weight 700, rest weight 500; drawn smaller (~74% of line 1, ~14 px)
   - no italic, no date/time

- **Content (fixed unless the user asks to change it):** the copy, styling, order,
  bold word and layout above stay as specified; the QR link is a placeholder until the
  real link is provided.
- **Fonts:** a single bundled OFL font — `assets/fonts/Alkatra.ttf` (+
  `Alkatra-OFL.txt`), a variable font used at weight 700 (“Memorias 3”, “Ujjal Dey”) and
  weight 500 (rest of attribution). No other font families; the Pi has no system fonts.
- **Palette:** 7-colour stripes top/bottom using the panel's palette colours
  (black, white, green, blue, red, yellow, orange).
- **Lifecycle / clean exit:**
  - On start: initialize/reset the panel and clear the screen, then show the banner.
  - After `banner_seconds`: clear the screen to white and put the panel to deep sleep;
    then the photo slideshow starts (if `stop` was not requested).
  - On **SIGINT/SIGTERM** (Ctrl-C, systemd stop): interrupts the wait immediately,
    wakes the panel, clears the screen and puts the panel to deep sleep, logs the
    interruption and exits cleanly with code 0.
  - On any error: clean up in `finally` (wake + clear + sleep where the panel was opened).
  - `display.close()` clears + deep-sleeps (no-op if already asleep) and is idempotent;
    failures during cleanup are logged as warnings.
- **Simulation:** `--simulate` (or `make run-local`) runs the exact same lifecycle with
  a simulated display that logs actions instead of touching SPI/GPIO.
- **QR dependency:** `qrcode>=8.0,<8.3` (Python 3.9+; the Pi installer pins
  `qrcode==8.2` in `.deps/`).

## Slideshow & photo library

After the banner, the app runs a slideshow from the `photos/` folder backed by a local
SQLite database (`data/ukukhumbula.db`, both paths set in `config.ini [slideshow]`).
Photos are picked one at a time, resized/fitted to the configured panel resolution
(`ImageOps.fit`, EXIF orientation applied) and shown; the panel is then put to deep
sleep keeping the image visible until the next interval. `SIGINT`/`SIGTERM` ends the
loop immediately; cleanup always wakes the panel, clears the screen and deep-sleeps
before exiting cleanly.

- **Folders / files:** `photos/` holds your photos (`jpg`, `jpeg`, `png`, `webp`, `bmp`,
  `gif`, `tif`, `tiff`; hidden files and subdirectories are ignored). A fresh install
  creates it empty — **no sample photos are committed or auto-generated**. For local
  dev/testing, sample files can be kept in the ignored `photos/` folder (never
  committed; `photos/` is excluded from rsync so each device keeps its own photos).
- **Uploader orientation:** vertical/portrait photos (height > width after EXIF) are
  skipped with a message (`VerticalPhotoError`/`UploadSkipped`); vertical checks happen
  from image metadata before full decoding where possible; different resolutions are
  center-cropped to fill the panel (`ImageOps.fit(..., centering=(0.5, 0.5))`).
- **Uploader CLI (`memorias3-uploader`):** no positional path on a terminal launches the
  bordered setup wizard: input path, recursive toggle, mode (`Append`/`Overwrite`/
  `Fresh`), and brightness/contrast/sharpness/saturation prompts (defaults Brightness
  `1.10` / Contrast `1.20` / Sharpness `1.30` / Saturation `1.30`, up to two decimals;
  `1.00` = unchanged); it displays the resolved output folder (installed default
  `/opt/memorias3/photos`), display format, mode, recursive flag and adjustment values
  in the setup/upload/final boxes. Relative `photos_dir`/`db_path` from
  `config.ini` resolve relative to the config file's directory (so running from any cwd
  writes to `/opt/memorias3/photos` and `/opt/memorias3/data/ukukhumbula.db`). CLI
  `--fresh`/`Fresh` mode calls `reset_photo_library`: deletes all files in `photos_dir`
  and all `photos` rows (resets ID sequence; keeps settings), after confirmation in the
  wizard. Flags: `--recursive`, `--overwrite`, `--fresh`, `--config`, adjustments.
  Each file is uploaded through an isolated worker subprocess (`isolate_files=True`,
  300 s timeout); worker kills (SIGKILL/OOM) and unexpected exceptions become per-file
  `UploadFailure`s and the batch continues. Final TUI and plain reports show counts plus
  all failed filenames/reasons. SIGINT/SIGTERM set a shared stop event; the active worker
  subprocess is terminated/waited, the batch returns `UploadReport(cancelled=True)`, keeps
  completed files, shows an interrupted TUI/plain summary, and exits code 0. Web UI
  Cancel upload aborts the current fetch via `AbortController`, stops the batch loop,
  keeps completed files/selection, and resets controls; server `_write_body` ignores
  BrokenPipe/ConnectionReset from cancelled requests. Web `POST /api/upload` uses the
  same `PhotoUploader` options as the CLI: `brightness`/`contrast`/`sharpness`/
  `saturation` default `1.10`/`1.20`/`1.30`/`1.30`, `overwrite=0|1`, and `fresh=1` (resets the library once
  before that upload via shared `_reset_photo_library`, clearing files/rows/image
  cache/history); it runs `isolate_files=True` so each web file is converted in the
  same isolated worker subprocess with the same 300s timeout/OOM/kill error reporting
  as the CLI batch. The web UI fresh batch still confirms and calls
  `POST /api/library/reset` once before uploading all selected files.
- **Generic panel detection (`panel.py`):** `inspect_driver()` parses the selected
  driver's `waveshare_epd/<driver>.py` source (any installed/custom driver) for
  `putpalette` (exact RGB palette), two-buffer `display(black, red)`, `getbuffer_4Gray`,
  or `convert('1')` mono conversion; known bundled panels have fallbacks if source isn't
  on `sys.path`. The detected format labels the configured display (MONO / BWR / GRAY4 /
  COLOR6 / COLOR7 / generic PALETTE / RGB); no extra install-time palette question is
  needed (config `color_mode` still allows explicit overrides). Uploads themselves are
  full-colour JPEGs and the display layer/driver quantizes to the panel palette or
  dithers to B/W/BWR when showing.
- **Photo pipeline (matches original ImageProcessor):** ICC profile → sRGB (Display P3
  iPhones), center-crop/LANCZOS fit to panel resolution, optional adjustments in order
  saturation/colour → brightness → contrast → sharpness where each CLI/Web/API value is
  a Pillow enhancement factor directly (`1.00` = unchanged, `1.10` = +10%, `0.90` = -10%,
  displayed up to two decimals; defaults Brightness `1.10` / Contrast `1.20` / Sharpness
  `1.30` / Saturation `1.30`; `0` = black/flat/gray where applicable), then save as
  **full-colour JPEG** (`.jpg`, quality 95) — no uploader-side palette quantization or
  dithering. The old `epaper.py` palette/dithering helpers stay available for direct
  utility tests/experiments, but photo files are JPEG and the panel driver applies its
  own ink palette at display time. Web upload options mirror CLI defaults (sliders at
  `1.10`/`1.20`/`1.30`/`1.30`, two-decimal step `0.01`, no dither select).
- **Empty library / no photos screen:** if there are no visible photos, after the
  banner (if enabled) the app shows a simple plain message **"No photos found" /
  "Add photos to get started"** (plain centered regular-weight Alkatra text, panel
  size, no stripes/bold) for **5 minutes / 300 seconds** (`NO_PHOTOS_MESSAGE_SECONDS` in
  `slideshow.py`), then clears the screen, puts the panel to deep sleep and exits
  cleanly (exit code 0). Run the app again after adding photos.
- **Sleep window / sleep screen:** during `sleep_start`–`sleep_end` (local time,
  supports overnight windows; invalid values fall back to `01:00`–`07:00`) the app
  clears the screen and shows only the regular-weight **"Sleeping..."** text
  (`SleepScreenRenderer` in `sleep_screen.py`, ~16 px at 600×448 scaled by height//28
  clamped 10..16 and width-fitted so the whole text stays inside the panel at a
  random readable position). It is shown **once per sleep period** and stays until
  sleep ends; each new sleep period enters with a new random position (avoids the
  previous sleep position via `last_sleep_position`). No partial refresh is supported
  by `epd5in65f` (full `Clear` + `display` only). When the window ends it logs
  `sleep mode ended; resetting and refreshing display`; the first slideshow update
  calls `display.open()` (init/reset) + `display.clear()` full refresh before showing
  the next photo/message, then resumes. Startup banner is skipped if started during
  the window. `sleep_enabled=false` disables it. CLI `--sleep-mode`/`--sleep` shows
  the sleep screen once until stopped (skips banner/photos).
- **Single instance:** `cli()` acquires `InstanceLock(<db_path>.lock)` before
  signals/run; if already held it logs the owner pid/lock path and returns exit code
  **3** without touching display/photos. Lock released in `finally`; OS releases it on
  crash; lock file kept for reuse.
- **Single-photo CLI mode:** `--photo ID_OR_FILENAME` (`resolve_photo` accepts DB photo
  id or filename/basename) skips banner and slideshow and shows only that photo
  forever until stopped (`run_single_photo`, no DB count change); missing/invalid
  selector raises `PhotoSelectionError` -> CLI exit 1. `--sleep-mode` and `--photo`
  are mutually exclusive.
- **Web UI / API (`web_server.py` + `web_ui.html`):** stdlib ThreadingHTTPServer
  started in `app.run(web=True)` from CLI; `[web]` in `config.ini` holds `host`
  (default `0.0.0.0`), `port` (default `80`), `hostname` (empty = auto
  `<platform.node()>.local`); `WebConfig.base_url()` builds the public URL used for
  browser access **and the banner QR code** (`show_banner(..., qr_data=config.web.base_url())`).
  API: `GET /`, `/api/photos/<id>` (single photo metadata), `/api/status` (display, slideshow control state, sleep state,
  settings, counts, FIFO history newest-first with `latest` + `current` flags where
  `current` marks only the history cursor entry by index), `/api/settings`
  (`SettingsService` validation + DB save), `/api/photos?page=&page_size=&search=`
  (paginated/searchable), `/api/photos/<id>/thumbnail` (160x120 JPEG),
  `/api/photos/<id>/preview`; `POST /api/settings`, `/api/control`
  (`pause`/`resume`/`toggle_pause`/`next`/`previous`/`show_now`/`show_history`/
  `sleep_now`/`wake_now`),
  `/api/upload?filename=&brightness=…&contrast=…&sharpness=…&saturation=…&overwrite=0|1`
  (raw body -> `PhotoUploader.upload_bytes`; same adjustments/overwrite as CLI),
  `POST /api/library/reset` (web Fresh-start upload: clears all photo files + DB rows,
  keeps settings, clears image cache/history), `/api/status` includes `photos_dir`;
  `PATCH /api/photos/<id>` (`visible`/`favorite` flags via `update_photo_metadata`),
  `DELETE /api/photos/<id>` (physical delete: `delete_photo` unlinks the photo file and
  deletes its SQLite row, clears matching image-cache entries, removes the photo from
  `PhotoHistory`, clears current display reference if it was displayed; 404 if missing). Browser UI uses Bootstrap 5
  dark theme + Font Awesome (CDN) with primary-blue/neutral accent (no yellow default),
  mobile-first responsive CSS, menus Status / Upload Photos / List Photos / Settings;
  Status shows six equal-height responsive 3/2/1 cards, first Current photo with
  compact 92px thumbnail + name + id, then Slideshow, Photos, Display, Sleep window,
  Uptime from `uptime_seconds`; `/api/status` uses SQL aggregate counts
  (`count_photos`), `/api/photos` filters/searches/paginates in SQL (`list_photos_page`),
  live slideshow countdown
  (`phase` from `SlideshowControl`: initiating/loading/displaying/sleeping/terminating;
  loading covers photo load + e-ink refresh, displaying covers shown photo/wait/paused,
  sleeping is sleep mode only, offline when API unreachable; `next_change_in_seconds`
  countdown `Displaying · next in 1m`/`45s`, status auto-refresh every 3s + 1s local
  tick; shared `formatCountdownDuration`; paused freezes `Displaying · next in ...`)
  whose frame uses the panel
  aspect ratio (`--panel-ratio`, refined from image natural size on load), mode badge `Banner`/`Sleeping`
  etc., controls Previous(primary) / Pause(warning)/Resume(info) / Next(success),
  Sleep now (danger) / Wake up now (info) / Favorites only (outline-warning, active
  warning with countdown; label uses configured `favorites_only_hours`); clicking a
  history thumbnail opens the shared photo-details modal after fetching
  `/api/photos/<id>` (Show now disabled for the currently displayed photo; favorite /
  visibility / delete available) — button enabled/disabled from status
  (`updateControlButtonStates`: Slideshow -> Previous[if history]/Pause-Resume/Next/
  Sleep now/Show now; Sleeping -> only Wake up now; paused -> Previous/Next disabled;
  Banner/Idle/No photos/Single photo -> playback controls disabled) and during an
  in-progress operation — and history thumbnails highlighted by `current` (primary border,
  no Latest label); optimistic status updates + `/api/status` polling
  (`waitForStatus`) reflect actions before the e-paper refresh completes; List Photos search + grouped Bootstrap filter radio buttons (All/Hidden/Favorites)/pagination/thumbnail cards (live count polling via `refreshPhotoLive` while active) (shown-count
  overlay, one-line filename; responsive 3/4/6-column grid, max 60 photos per page with
  pagination controls, no page-size selector)
  + click modal with preview, Visible/Favorite/Display count
  as pill badges, Show now (disabled for currently displayed photo) + visible/favorite
  toggles + Delete photo with Bootstrap confirmation modal (physical file + DB row
  delete); toast notifications render top-right below the navbar with status colours
  success/error/warning/info; Upload Photos shows Output folder
  (`status.photos_dir`), four adjustment sliders, Upload mode radio group Append
  (default, `_2`/`_3` on collisions) / Overwrite / Fresh start (confirmation modal
  calling `/api/library/reset` once before batch), progress summary counts
  uploaded/skipped/failed, selected previews and results with thumbnails; Settings are full-width group cards (Startup banner / Sleep schedule
  / Slideshow) with fields inside in a responsive 3-column row (blank+disabled
  when toggled off). Control guide/help texts were
  removed. The single right-aligned
  header Refresh button (`btn-header-refresh`, `refreshCurrentPage()`) reloads the
  active section's data (status / photos / settings / upload form); card/list Refresh
  and Reload buttons were removed; there is no periodic auto-refresh.
- **Slideshow control (`slideshow_control.py`):** shared thread-safe state for web/API:
  pause/resume/toggle, next/previous/show-photo/sleep-now/wake-now requests;
  `wait_interval` freezes remaining time while paused and returns STOP/NEXT/PREVIOUS/
  SHOW_PHOTO/SLEEP_NOW/WAKE_NOW/TIMEOUT; `wait_sleep` waits for sleep end or WAKE_NOW.
  CLI signal handler calls `notify_all()` on stop. Previous command shows
  `history.rewind(1)` or `history.latest()` if only one history entry, via
  `_show_previous_from_history` (navigating one entry older than the currently shown
  photo, staying at the oldest), updating `current_photo_id`/filename so the web UI
  highlights the displayed photo. Sleep now sleeps until `SleepSchedule.next_end()`
  (the configured `sleep_end` time); wake now interrupts sleep immediately and resumes
  the slideshow (staying awake until the end of any active window).
- **Heartbeat LED (`heartbeat.py`):** optional calm PWM heartbeat status LED using
  gpiozero `PWMLED` (lazy import), own daemon thread smooth cosine breathing (~2.4 s,
  values 0.04–0.65), stopped/off/closed on app exit; `[heartbeat] enabled/pin` in
  config.ini (default enabled true, pin 22). Config validates pin 0..27 and rejects
  display-reserved GPIO pins `{8,10,11,17,18,24,25}` (Waveshare SPI CE0/MOSI/SCLK +
  RST/PWR/BUSY/DC); app only starts hardware LED when not `--simulate`.
- **In-memory loaded-photo history (FIFO):** `PhotoHistory` in `photo_history.py` is
  a fixed-size FIFO deque of `HistoryEntry(photo_id, filename, image)`. Slideshow adds
  every successfully loaded photo (before display); capacity is read from DB
  `settings.photo_history_limit` each cycle (default 10, 0 disables) and resizing
  evicts oldest entries immediately. `rewind(steps)` returns the photo `steps` back
  from newest (for future rewind UI/API); internal history is cleared on exit (images
  released). Tests inject a `PhotoHistory` into `run_slideshow(..., history=...)` to
  inspect entries.
- **First run / install initialization:** `make install-deps` runs the init step; if the
  app starts without it, the same happens on the first app run: DB/tables/settings are
  created, `photos/` is created empty and any existing files get `photos` rows
  (`visible=1`, `favorite=0`, `display_count=0`). Later runs sync the file list (new
  files added, removed files deleted from the DB) while preserving existing
  metadata/settings.
- **Tables (both plural):**
  - `photos`: `id`, `filename` (unique), `visible` (0/1), `favorite` (0/1),
    `display_count` (>= 0), `created_at`, `updated_at` (ISO-8601 UTC; triggers bump
    `updated_at` on update).
  - `settings`: `key` (PK), `value`, `created_at`, `updated_at` (same timestamp
    behaviour).
- **Settings seeded on first run (editable in the DB, no app config needed):**

  | Key | Seed/default | Meaning |
  | --- | --- | --- |
  | `interval_minutes` | `1` | Minutes each photo stays on screen (read from DB every cycle; must be > 0) |
  | `banner_seconds` | `5` | Seconds the startup banner stays on screen (must be > 0) |
  | `show_banner` | `true` | Boolean (`1`/`0`, `true`/`false`, `yes`/`no`, `on`/`off`): show the startup banner |
  | `sleep_enabled` | `true` | Boolean: enable the daily sleep window |
  | `sleep_start` | `01:00` | Sleep window start, local time `HH:MM` (24h) |
  | `sleep_end` | `07:00` | Sleep window end, local time `HH:MM` (24h) |
  | `photo_history_limit` | `10` | Max length of the bounded FIFO in-memory loaded-photo history (0 disables; invalid/negative falls back to 10) |

  Example: `sqlite3 data/ukukhumbula.db "UPDATE settings SET value='15' WHERE
  key='interval_minutes';"`
- **Selection:** random among **visible** photos with the lowest `display_count`
  (fair rotation — every photo gets a turn, counts never drift more than one apart);
  hidden (`visible=0`) photos are skipped; `display_count` increments after a photo is
  shown successfully. If a photo fails to load/display it is logged and skipped for the
  current cycle (not counted). With no visible photos the app waits and retries.
- **Colour handling (`config.ini [display] color_mode`):**
  - `auto` (default): detects two-buffer B/W/Red drivers (`display(black, red)`) and
    splits images into black/red planes; other single-buffer drivers receive RGB and
    apply their own conversion (7-colour, mono, ...).
  - `mono`: 1-bit black/white with Floyd–Steinberg dithering.
  - `bwr`: quantize to black/white/red (two-plane drivers split automatically).
  - `color`: RGB passed to the driver's own palette.
  - `gray4`: 4-level greyscale using drivers that provide `init_4Gray`/`Init_4Gray`,
    `getbuffer_4Gray` and `display_4Gray`.
- **Runtime data is never committed:** `data/`, `*.db`, `*.sqlite*`, `photos/` and logs
  are git-ignored; `data/` and `photos/` are excluded from rsync so each device keeps
  its own database and photos across deploys.

## Engineering standards (24×7)

- **Python best practices & PEP 8:** enforced by `ruff` (line length 100, rules
  `E,F,I,UP,B,SIM`); type hints and docstrings on public functions; Python 3.9+
  compatible; stdlib preferred, minimal dependencies.
- **Modular layout:** single-responsibility modules — `cli.py` (argument parsing and
  entry point), `app.py` (core logic: `greet()`, `runtime_info()`, `run()`),
  `banner.py` (banner render/lifecycle), `display.py` (display backends),
  `config.py`, `logging_setup.py` (logging config, rotation, retention), `photos.py`,
  `photo_library.py` (SQLite library), `slideshow.py`, `uploader.py` (generic class-based
  photo import/convert service for CLI + future web uploader), `upload.py` (CLI), `__main__.py`.
  Tests mirror modules; shared fixtures live in `tests/conftest.py`.
- **DRY:** no duplicated logic or copy-pasted tests; shared helpers and fixtures
  (for example one shared log formatter for console and file).
- **Efficient for 24×7 on a Raspberry Pi:** low CPU and memory — no busy-wait loops
  (wait on events/sleeps), bounded state (no unbounded lists/caches/history), close
  files/images/handles with context managers, no leaked handlers or threads, lazy
  imports of heavy libraries, lazy `%s` log formatting.
- **OOP & typing (new code):** class-based modules with dataclasses/enums and full type hints
  (e.g. `PhotoUploader`, `DisplayImageConverter`, `ImageAdjustments`, `UploadReport` in
  `uploader.py`; reusable by the future web uploader).
- Full rules are in [`AGENTS.md`](AGENTS.md) and tracked as `R-CODE-1..6` in
  [`requirements.md`](requirements.md).

## Debugging

`make debug` (or `make debug-script ARGS="path/to/script.py"`) syncs, starts `debugpy`
on the Pi listening on `127.0.0.1:5678`, opens an SSH tunnel from `localhost:5678`, and
waits for a debugger to attach. Attach any DAP-compatible debugger to
`127.0.0.1:5678` and map the local project root to `<RPI_DIR>` on the Pi. Breakpoints
in local `src/` files bind to the copies on the Pi. If port 5678 is taken, use
`DEBUG_PORT=5679 make debug` (the tunnel uses the same port).

This project is developed in **PyCharm**, but no IDE-specific files are generated or
required: `.idea/` stays local and git-ignored, and there are no VS Code templates or
`.vscode/` folders. Every workflow command works from PyCharm's terminal (or any
shell).

## Running as a service

```bash
make service-install   # sync, install the unit, enable at boot, start/restart
make logs              # journalctl -u memorias3 -f on the Pi
make status
make restart
make stop
```

The current unit (`deploy/memorias3.service`) is a `Type=oneshot` service because
the hello-world app logs its greeting and exits. Switch it to `Type=simple` (with a
restart policy) once the app becomes a long-running service. To remove the unit:

```bash
./scripts/remote.sh ssh 'sudo systemctl disable --now memorias3 && sudo rm /etc/systemd/system/memorias3.service && sudo systemctl daemon-reload'
```

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| `Set RPI_HOST in deploy.conf` | `cp deploy.conf.example deploy.conf` and fill it in |
| SSH asks for a password or says `Permission denied` | `ssh-copy-id pi@<host>`; check `RPI_HOST` / `RPI_PORT` |
| `Host key verification failed` | Run `ssh <user>@<host>` once and accept the fingerprint |
| `rsync: command not found` on the Pi | `sudo apt install -y rsync` on the Pi |
| `debugpy is not installed` during `make debug` | `./scripts/remote.sh python -m pip install --user debugpy` |
| `bind [127.0.0.1]:5678: Address already in use` | Another debug session is running, or use `DEBUG_PORT=5679 make debug` |
| `make service-install` asks for a password | Sudo on the Pi wants a password; run it where you can type it, or configure passwordless sudo for that user |
| `ModuleNotFoundError: No module named 'ukukhumbula'` on the Pi | Run through `scripts/rpi/run.sh` or `make run`, or set `PYTHONPATH=src` |
| Missing Pillow/qrcode or `display config/driver not ready` | Run `make install-deps` on the Pi (installs deps into `.deps/`) |
| Banner looks unstyled/tiny on a new machine | Ensure `assets/fonts/` was deployed; if fonts are missing Pillow's default font is used |
| Anything else | Run `make doctor` first; it checks each piece one by one |

## Project layout

```text
src/ukukhumbula/
  __init__.py       package metadata / version
  __main__.py       `python -m ukukhumbula` entry point
  cli.py            argparse (--name, --config, --simulate, --log-file), signals, cli()
  app.py            core logic: greet(), runtime_info(), run() (DB settings -> banner -> slideshow)
  banner.py         "Memorias 3" banner render (Alkatra font, QR) + lifecycle
  display.py        Display protocol, WaveshareDisplay (colour modes: auto/mono/bwr/color/gray4), SimulatedDisplay
  config.py         load_config(): [display] driver/width/height/color_mode + [slideshow] photos_dir/db_path
  photos.py         photo file scanning + load_photo() (EXIF, crop-fit to panel size)
  photo_library.py  SQLite schema (photos+settings), sync/settings, reset_photo_library, fair pick, counts
  sleep_schedule.py SleepSchedule class: HH:MM parsing, local sleep window (incl. overnight), seconds until end
  instance_lock.py InstanceLock class: non-blocking POSIX flock on <db_path>.lock, pid written, InstanceAlreadyRunningError
  sleep_screen.py   SleepScreenRenderer: "Sleeping..." text (~16 px), random readable position, shown once per sleep period
  slideshow_control.py SlideshowControl/WaitResult: pause/resume/next/previous/show-now/sleep-now/wake-now state shared with web UI
  heartbeat.py      HeartbeatLed: PWM heartbeat LED on configurable GPIO (reserved display pins rejected)
  web_server.py     WebServer/SettingsService/WebRequestHandler: stdlib HTTP UI + JSON API + uploads
  web_ui.html       Bootstrap 5 dark / Font Awesome responsive UI (status/history, upload, photos, settings)
  favicon.svg       browser tab icon (blue Font Awesome camera-retro matching the header brand), served at /favicon.svg
  photo_history.py  PhotoHistory/HistoryEntry: bounded FIFO in-memory loaded-photo list + rewind(steps)
  init_library.py   `python -m ukukhumbula.init_library` CLI used by install-deps (empty photos dir + DB settings)
  epaper.py         6-color.act / N-color palettes, ICC->sRGB, Atkinson/Floyd-Steinberg dithering
  panel.py          generic driver-source inspection (palette/B&W/BWR/gray4 capabilities)
  uploader.py       generic uploader (formats/HEIC/RAW loader, full-colour JPEG conversion, adjustments, DB rows, isolated worker, fresh reset)
  upload.py         `python -m ukukhumbula.upload` CLI TUI/wizard, modes (append/overwrite/fresh), path resolving, failure summary
  slideshow.py      slideshow loop (DB interval, display show/sleep, sleep screen/forced sleep, single-photo mode, no-photos message 300s then clear+exit, cleanup)
  logging_setup.py  console + daily rotating file log, ISO-8601 UTC format, 7-day retention
assets/fonts/       bundled OFL font: Alkatra.ttf + Alkatra-OFL.txt (single font for the whole app)
photos/             your photos (starts empty; not committed; local dev samples allowed)
data/               SQLite DB runtime dir (git-ignored, never synced)
tests/
  conftest.py       shared fixture: logging handler cleanup + RecordingDisplay double
  test_app.py       tests for greet(), runtime_info(), run() with DB-driven banner/slideshow
  test_banner.py    banner copy/styles, QR placement, palette, cleanup/interrupt/error tests
  test_cli.py       CLI args, --simulate, log lifecycle, SIGINT/SIGTERM clean exit tests
  test_config.py    config.ini loading, defaults and validation tests
  test_display.py   Waveshare adapter lifecycle/errors/colour modes + simulated display tests
  test_photos.py    photo scanning/loading tests
  test_photo_library.py  schema, empty/init sync, timestamps, settings, selection/count tests
  test_init_library.py  install-time empty library CLI tests
  test_upload.py    uploader formats/full-colour JPEG/adjustments/collisions/DB ids + upload CLI tests
  test_slideshow.py slideshow loop, DB interval, no-photos 300s message/exit, error handling, cleanup tests
  test_logging_setup.py  format, rotation settings, 7-day pruning, handler replacement
config.ini          app config: [display] driver, width, height, color_mode; [slideshow] photos_dir, db_path
logs/               runtime running log (git-ignored, not synced)
scripts/
  deploy.sh         rsync to Pi + bootstrap
  package_release.sh Build wheel + Raspberry Pi zip package (memorias3-installer, wheel, memorias3 CLI, config.ini)
  packaging/         memorias3-installer (interactive display prompt + dependency/service install), memorias3 CLI
  remote.sh         laptop-side commands (run, script, python, install-deps, debug, logs, service-install, ssh, ...)
  doctor.sh         read-only health check (includes e-Paper deps, driver, SPI)
  rpi/              scripts that run on the Pi:
    env.sh          shared helper: resolves $PYTHON and adds src/ + .deps/ to PYTHONPATH
    python.sh       sources env.sh, runs the Pi's Python
    run.sh          python.sh -m ukukhumbula
    debug.sh        python.sh under debugpy
    install-deps.sh reads config.ini, installs pinned Waveshare driver + qrcode==8.2 + pillow-heif/rawpy into .deps/ if needed, verifies driver + resolution, initializes empty photos dir + DB
    memorias3-uploader runs `python -m ukukhumbula.upload` (photo upload/convert tool)
    bootstrap.sh    creates the venv, prints the interpreter
    install-service.sh  renders and installs the systemd unit
.deps/              Pi-only installed Python deps (Waveshare library, qrcode, pillow-heif, rawpy; git-ignored, not synced)
deploy/
  memorias3.service    systemd unit template (Type=simple, Restart=on-failure)
.github/workflows/ci.yml  ruff + pytest on Python 3.14 only
deploy.conf.example   copy to deploy.conf and edit
deploy.conf           local Pi settings, git-ignored (never committed)
README.md            end-user setup directly on a Raspberry Pi (install/run/settings)
DEVELOPMENT.md      this development guide (Mac + remote Pi over SSH)
AGENTS.md             living guide for OpenCode and contributors
requirements.md       living requirements document
llms.txt              short project summary for LLM tools
Makefile
pyproject.toml        (uv.lock is generated locally by uv, git-ignored, never committed)
LICENSE               MIT
```

## Constraints & guardrails

- **Banner copy/format:** don't change the banner text (**“Memorias 3”** as largest
  in Alkatra weight 700; **“Project Ukukhumbula”** plain Alkatra weight 500;
  **“Designed and Built by **Ujjal Dey**.”** with *Ujjal Dey* weight 700 on a smaller
  second line; no italic, no date/time), the centred single-column order (header at
  top → QR code low → attribution lines near the bottom), fonts or palette without the
  user asking. The QR code is a placeholder until the real link is provided.
- **Python & dependency bounds:** keep code Python 3.9+ compatible (`requires-python =
  ">=3.9"`); remote Pi runs Python 3.13.5. Dependencies are bounded:
  `pillow>=10`, `numpy>=1.24`, `qrcode>=8.0,<8.3` (qrcode 8.3+ requires Python 3.10; numpy
  is already system-installed on the Pi by `install-deps.sh`); the Pi installer
  pins `qrcode==8.2` and the Waveshare library commit in `.deps/` — update
  `scripts/rpi/install-deps.sh` whenever dependencies change.
- **Fonts:** the app uses **Alkatra only** (one TTF + `Alkatra-OFL.txt` under
  `assets/fonts/`) — never depend on system fonts being installed on the Pi, and don't
  add other font families without the user asking.
- **Banner & slideshow settings:** user-changeable settings live in the SQLite
  `settings` table, not `config.ini` — `banner_seconds` (default 5, > 0),
  `show_banner` (boolean; seeded true),
  `interval_minutes` (default 1, > 0). Don't hardcode current user values in tests.
  `config.ini` stays app-level (`[display] driver`, `width`, `height`, `color_mode`;
  `[slideshow] photos_dir`, `db_path`).
- **Fresh install / photos:** a fresh installation has **no photos** — `photos/` is
  created empty and the DB `photos` table has zero rows (no sample images committed or
  auto-generated). With no visible photos the app shows **"No photos found" / "Add photos to
  get started."** for 5 minutes/300 seconds after the banner (if enabled), then clears the screen,
  deep-sleeps and exits. Dev/test sample photos may stay in the ignored local `photos/` folder
  but are never committed; DB (`data/`) and logs are never committed either.
- **Cleanup:** wake + clear + deep sleep on start, normal finish, SIGINT/SIGTERM and
  errors; clean exit code 0 on interruption.
- **Git:** never commit anything unless the user explicitly asks; ask first. Push to
  `origin` only after a feature/milestone or on explicit request; never commit
  `deploy.conf`, `.deps/`, `.venv/`, logs, caches or generated files.
- **Docs:** always update the setup/usage instructions in `README.md` (end-user Pi
  install/run) and `DEVELOPMENT.md` (dev workflow) as well as `AGENTS.md`,
  `requirements.md`, `llms.txt` when setup, dependencies, display behaviour or
  configuration changes.

## Git workflow

- `origin` is this project's repository: `git@github.com:ujjaldey/Ukukhumbula.git`.
  The original template is kept as the `template` remote for reference.
- **Never commit anything unless the user explicitly asks — ask the user before
  committing.** When approved, commit locally on `develop` with a clear message.
- Pushes go to `origin` only after a feature/milestone is finished, or when explicitly
  requested (and only to `origin`, never `template`).
- Never commit secrets, local-only files, IDE config or **generated/runtime artifacts**
  (`deploy.conf`, `.env*`, SSH keys/tokens, `.idea/`, `logs/`, `.venv/`, `.deps/`,
  `__pycache__/`, caches, `.DS_Store`, `uv.lock`) or real IPs/hostnames/remote paths
  in tracked docs.

## Roadmap

Phase 0 (hello world on the Pi over SSH) is done. Phase 1 (e-ink image display) is in
progress: the display hardware is confirmed (Waveshare 5.65inch e-Paper Module (F),
600×448, 7 colours), the dependency install (`make install-deps`) and the banner
screen are verified on the Pi, and the slideshow + SQLite photo library is implemented
(202 local tests, docs updated; final Pi run pending). Remaining open questions (e.g.
running as a systemd service) are in [`requirements.md`](requirements.md).

**Favorites only:** Status has a **Favorites only** button (`/api/control` action
`favorites_only`) restricting selection to visible favorite photos for an in-memory
timer configured by DB `favorites_only_hours` (Next stays favorites-only); label shows
configured hours and remaining time, reverting to normal selection after expiry; not
persisted across restarts.

## License

[MIT](LICENSE) © 2026 Ujjal Dey. Boilerplate adapted from
[Raspberry-PI-Remote-Development](https://github.com/ujjaldey/Raspberry-PI-Remote-Development).

## Release packaging / CI

- `.github/workflows/ci.yml` runs lint + pytest on every push (all branches) and PR,
  Python 3.14 only.
- `.github/workflows/release.yml` triggers on push/PR targeting `release/**`: runs
  lint/tests and semantic versioning (`paulhatch/semantic-version@v6.0.2`,
  `version_from_branch: true`, `tag_prefix: ""`, `fetch-depth: 0`). Branch
  `release/v0.0` yields sequential patch versions (`0.0.20`, `0.0.21`, ...); the version
  is passed as `RELEASE_VERSION` to `scripts/package_release.sh` (which builds a
  version-overridden wheel + `memorias3-<version>-rpi.zip`). Both are uploaded as
  artifacts; on push a GitHub Release is created with tag `<version>`, attaches the
  wheel + zip assets, and includes quick install instructions in the release notes.
- Local: `make package` (or `RELEASE_VERSION=0.0.20 bash scripts/package_release.sh`)
  creates `dist/ukukhumbula-<version>-py3-none-any.whl` and
  `dist/memorias3-<version>-rpi.zip`.
- The zip contains `memorias3-installer` (styled progress; prompts all config values on fresh
  install and re-prompts with existing `config.ini` values pre-filled on reinstall;
  installs apt deps + pinned Waveshare driver files/decoders + wheel; initializes
  library; installs/enables `memorias3.service` with `CAP_NET_BIND_SERVICE` for ports
  like 80; removes legacy capability drop-in; `/etc/sudoers.d/memorias3` NOPASSWD
  systemctl rules), `memorias3` CLI, `config.ini`, wheel, `README.md` copied from
  `USER_GUIDE.md`, and `scripts/memorias3-uploader`, `scripts/memorias3-uninstaller`.
  Installed helper commands go directly to `/usr/local/bin/` with the same names:
  `memorias3-installer`, `memorias3-uploader`, `memorias3-uninstaller`.
- Service commands on the Pi: `memorias3 start|stop|restart|status|logs|enable|disable`
  (installed to `/usr/local/bin/memorias3`).
