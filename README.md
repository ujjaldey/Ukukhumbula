# UKUKHUMBULA (Memorias3)

<p align="center">
  <a href="https://github.com/ujjaldey/Ukukhumbula/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/ujjaldey/Ukukhumbula/ci.yml?branch=develop&label=build" alt="Build passing"></a>
  <a href="https://github.com/ujjaldey/Ukukhumbula/actions/workflows/ci.yml"><img src="https://img.shields.io/badge/tests-257%20passed-brightgreen" alt="Tests passing"></a>
  <a href="https://github.com/ujjaldey/Ukukhumbula/actions/workflows/release.yml"><img src="https://img.shields.io/github/actions/workflow/status/ujjaldey/Ukukhumbula/release.yml?label=release%20build" alt="Release build"></a>
  <a href="https://github.com/ujjaldey/Ukukhumbula/releases/latest"><img src="https://img.shields.io/github/v/release/ujjaldey/Ukukhumbula?display_name=tag&label=release" alt="Release tag"></a>
  <a href="https://github.com/ujjaldey/Ukukhumbula/releases"><img src="https://img.shields.io/github/downloads/ujjaldey/Ukukhumbula/total?label=downloads" alt="Release downloads"></a>
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/Python-3.14-3776AB?logo=python&logoColor=white" alt="Python 3.14"></a>
  <a href="https://www.raspberrypi.com/"><img src="https://img.shields.io/badge/Raspberry%20Pi-64--bit-C51A4A?logo=raspberrypi&logoColor=white" alt="Raspberry Pi (64-bit OS required)"></a>
  <a href="https://www.raspberrypi.com/software/"><img src="https://img.shields.io/badge/Raspberry%20Pi%20OS-64--bit-C51A4A?logo=raspberrypi&logoColor=white" alt="Raspberry Pi OS 64-bit"></a>
  <a href="https://www.waveshare.com/wiki/Main_Page"><img src="https://img.shields.io/badge/Waveshare-e--Paper-0A7EA4" alt="Waveshare e-Paper"></a>
  <a href="https://www.sqlite.org/"><img src="https://img.shields.io/badge/SQLite-3-003B57?logo=sqlite&logoColor=white" alt="SQLite"></a>
  <a href="https://docs.astral.sh/ruff/"><img src="https://img.shields.io/badge/code%20style-ruff-000000" alt="Code style: ruff"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-Personal%20Use%20(Non--Commercial)-orange" alt="License: Personal Use (Non-Commercial)"></a>
</p>

A personal Python e-ink photo frame for a **64-bit Raspberry Pi** (including
**Raspberry Pi Zero 2 W**) running **Raspberry Pi OS 64-bit** (`aarch64`; generic
64-bit Debian works too): it shows
a startup banner, rotates photos from a local SQLite-backed library on a Waveshare
e-Paper display, and provides a built-in hostname web UI for controls, uploads and
settings.

This repository README is for **developers/contributors**. End-user documentation
ships separately inside every release package. The installed version is shown in the
web UI footer and as the last line of the startup banner.

## Documentation map

- **Users:** [`USER_GUIDE.md`](USER_GUIDE.md) — installation from the release zip,
  display selection, web UI, `memorias3` service commands, reinstall/uninstall.
  During packaging this file is copied into the release zip as **`README.md`**.
- **Developers:** [`DEVELOPMENT.md`](DEVELOPMENT.md) — MacBook/SSH workflow, remote Pi
  setup, Makefile targets, internals, tests and debugging.
- **Requirements:** [`requirements.md`](requirements.md)
- **Agent/contributor rules:** [`AGENTS.md`](AGENTS.md)

## Development quick start (MacBook)

Prerequisites: Python 3.9+ (CI uses 3.14), `uv`, `make`, `git`.

```bash
make install          # uv sync --extra dev
make test             # pytest locally (no Pi needed)
make lint             # ruff check + format check
make format           # auto-format
make run-local        # run with --simulate (no SPI/GPIO); serves the web UI
```

## Pi over SSH (remote development)

Copy `deploy.conf.example` to `deploy.conf` (git-ignored) and fill in your Pi details,
then use:

```bash
make doctor           # check SSH, Pi deps, display driver, SPI, service
make deploy           # rsync source + prepare Pi venv
make run              # sync then run the app on the Pi (foreground)
make run-remote       # run already-deployed code on the Pi
make debug            # run under debugpy on the Pi
make logs             # journalctl -u memorias3 -f
make status / restart / stop
make service-install  # install/update the memorias3 systemd unit
```

## Packaging and releases

- Local package build: `make package` (same as `bash scripts/package_release.sh`) →
  `dist/ukukhumbula-<version>-py3-none-any.whl` and
  `dist/memorias3-<version>-rpi.zip`.
- **Release workflow (`release/**` push or PR):**
  - Semantic versioning (`paulhatch/semantic-version`, `version_from_branch: true`,
    empty tag prefix): branch `release/v0.0` produces sequential patch versions
    `0.0.20`, `0.0.21`, `0.0.22`, …
  - Runs lint + tests, builds versioned wheel + Raspberry Pi zip, uploads workflow
    artifacts, and on push creates a GitHub Release tagged with the version, attaching
    both assets and the fresh-Pi installation instructions.
- **Release zip contents:** `memorias3-installer`, `wheel/ukukhumbula-<version>-...whl`,
  `memorias3` service CLI, `config.ini`, `LICENSE`, `README.md` copied from
  `USER_GUIDE.md`, and `scripts/memorias3-uploader`, `scripts/memorias3-uninstaller`.
  Installation copies these helpers to `/usr/local/bin/` and links
  `memorias3-installer`, `memorias3-uploader`, `memorias3-uninstaller` in
  `/usr/local/bin/`.
- **Installer behavior:** fixed-screen bordered TUI dashboard on an interactive terminal
  (single status line + progress bar + elapsed timer, command output captured to log and
  shown on failure; plain linear output when piped). Ends with success/failure box,
  `Reboot now? [y/N]` prompt, and an **Available commands** table (service, uploader,
  uninstaller, reinstall). Authenticates sudo before entering the fixed-screen TUI
  (so password prompts are visible) and keeps the sudo timestamp alive during a long
  install. Bundled drivers are verified after copy and retained under
  `wheels/waveshare_epd/` so reinstall/repair works even without the extracted zip;
  driver verification reports a clean error instead of a traceback. Fixes a missing
  `/etc/hosts` hostname entry first if needed (removes
  the `sudo: unable to resolve host` warning), stops a running `memorias3` service
  first (releasing GPIO/SPI so driver verification cannot hit `GPIO busy`). Fresh
  install prompts for all `config.ini` values (display driver/size, color mode, web
  host/port/hostname, heartbeat LED/pin, photos folder, DB path) with validated defaults
  and writes them into `config.ini` preserving comments. Installs only missing apt
  packages (no `git`), downloads pinned Waveshare driver files directly (no full repo
  clone; common panels use bundled `waveshare_epd` driver files offline, custom drivers
  fetch with timeouts/retries/CDN fallback), installs `qrcode` from PyPI directly and
  installs optional HEIC/RAW decoder wheels for 64-bit ARM (cleanly skips if unavailable), installs the wheel, initializes
  the photo library,
  installs/enables `memorias3.service` with `CAP_NET_BIND_SERVICE`
  (without a capability bounding set so `sudo`/Restart App works; removes any legacy
  `memorias3.service.d/port80.conf` drop-in) and sudoers restart permissions, writes
  `/opt/memorias3/version.txt`, stores the wheel in
  `/opt/memorias3/wheels/`, removes `/tmp/memorias3-installer` when it is not the
  shell's current directory (and instructs `cd - && rm -rf /tmp/memorias3-installer
  memorias3-<version>-rpi.zip` after install), and creates
  `~/memorias3 -> /opt/memorias3`. Reinstall re-prompts config values with existing
  `config.ini` values pre-filled as defaults (Enter keeps them) and preserves
  `photos/`, `data/` and `logs/`; `memorias3 uninstall [--purge]` is available.
- **Uploader CLI behavior:** `memorias3-uploader` with no path in a terminal opens a
  bordered setup wizard (input file/folder, recursive yes/no, mode Append / Overwrite /
  Fresh, brightness/contrast/sharpness/saturation) and shows the resolved output folder
  (`/opt/memorias3/photos` for the installed config). Relative `photos_dir`/`db_path`
  resolve from the config file's directory, so output paths do not depend on the
  caller's current directory. Non-interactive flags: `--recursive`, `--overwrite`,
  `--fresh`, and adjustment flags; all adjustments default to `0` (unchanged). Fresh
  mode deletes all existing photo files and DB photo rows (settings preserved) after
  confirmation. Each CLI file runs in an isolated worker subprocess; killed/OOM or
  unexpected per-file failures are recorded and the batch continues; the final
  TUI/plain summary lists all failed filenames. The upload TUI header/summary displays
  Source, Output, Display, Mode, Recursive and the selected
  brightness/contrast/sharpness/saturation values.
- **Generic display detection:** the uploader inspects the selected Waveshare driver
  source (installed in `.deps/` or bundled) to detect its palette/B&W/BWR/two-plane
  capabilities. `epd7in3e` (default) -> 6-colour E6, `epd5in65f` -> 7-colour,
  `epd7in5_V2`/`epd2in13_V3` -> B/W, `epd7in5b_V2` -> B/W/Red, and custom drivers with a
  `putpalette` palette are recognized automatically. Display selection stays a single
  installer/config parameter (`[display] driver/width/height/color_mode`); no separate
  palette prompt is needed. The display layer/driver quantizes full-colour photos to
  the panel's ink palette or B/W/BWR dithering when showing them.
- **Photo quality pipeline:** matches the original Memorias ImageProcessor logic:
  embedded ICC profiles (e.g. iPhone Display P3) are converted to sRGB, the image is
  center-cropped/resized (LANCZOS) to the panel resolution, optional adjustments run in
  the order saturation/colour -> brightness -> contrast (plus optional sharpness), and
  all adjustment factors default to **Brightness 1.10 / Contrast 1.20 / Sharpness 1.30
  / Saturation 1.30** (values support up to two decimals; `1.00` = unchanged; enter
  e.g. `1.10` or `0.90`). The uploader writes a
  **full-colour JPEG** (like the original script) sized for the panel; no upload-time
  palette quantization or BMP conversion is done. Vertical/portrait photos and photos
  smaller than the panel in both dimensions are skipped with a message. The web Upload
  Photos card mirrors these options: four sliders default `1.10 / 1.20 / 1.30 / 1.30`,
  Append (default) /
  Overwrite / Fresh start modes (fresh uses a Bootstrap confirmation modal and
  `POST /api/library/reset` to clear photos + DB rows while preserving settings),
  output folder display, and final uploaded/skipped/failed count text; `/api/status`
  includes `photos_dir`. Photo modals (from List Photos, Status current photo, or a
  history thumbnail) include a **Delete photo** button with a Bootstrap confirmation
  modal that physically deletes both the photo file and its SQLite row (clearing
  caches/history); toasts appear top-right below the navbar with success/error/warning/
  info colours. Web uploads use the exact same `PhotoUploader` pipeline as
  the CLI (full-colour JPEG conversion, collision/overwrite handling, vertical and
  too-small skips, per-file failure messages), run each file in an isolated worker
  subprocess with the same 300s timeout/OOM reporting, and accept `fresh=1` on
  `/api/upload` for single-file fresh reset parity.
- **Uploader interruption:** CLI handles SIGINT/SIGTERM by terminating the active worker
  subprocess, keeping already-completed files, showing an "Upload interrupted" summary
  and exiting cleanly (code 0). Web UI has a **Cancel upload** button that aborts the
  active request/loop, keeps completed files/selection, resets controls, and the server
  ignores broken-pipe responses from cancelled browser requests.
- **CI (`.github/workflows/ci.yml`):** lint + pytest on every push/PR, Python 3.14.

## Project layout

```text
src/ukukhumbula/     app, CLI, display driver adapter, banner, slideshow, web UI/API,
                     SQLite library, uploader, heartbeat, sleep scheduling
assets/fonts/        bundled Alkatra font (+ OFL)
config.ini           app-level display/slideshow/web/heartbeat config
deploy/              memorias3 systemd unit template
packaging/           release-zip memorias3-installer and memorias3 CLI
scripts/rpi/         Pi-side scripts used by the remote Makefile workflow
scripts/             deploy/remote/doctor/package scripts
tests/               pytest suite (runs locally on macOS/Linux)
USER_GUIDE.md        end-user guide (packaged as README.md inside the release zip)
```

## License

**Personal Use License (Non-Commercial)** — free to use and modify for personal,
non-commercial purposes; commercial use is prohibited. See [`LICENSE`](LICENSE).
