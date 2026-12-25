# Requirements — UKUKHUMBULA

_Last updated: 2026-12-26. This is a living document: update it whenever requirements
are added, changed, clarified, completed or ruled out._

**Status legend:** ✅ confirmed & implemented · 🚧 confirmed, not yet built ·
❓ open question / TBD

## 1. Product

| ID | Requirement | Status |
| --- | --- | --- |
| R-PROD-1 | UKUKHUMBULA is a personal, Python-based Raspberry Pi IoT application. | ✅ |
| R-PROD-2 | UKUKHUMBULA displays images on an e-ink display attached to the Raspberry Pi. | 🚧 Phase 1 (planned, details TBD) |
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
| R-DEV-9 | Keep `README.md` and `llms.txt` consistent with actual commands and behaviour. | ✅ (ongoing rule) |
| R-DEV-10 | The project has its own Git repository: `origin` = `git@github.com:ujjaldey/Ukukhumbula.git`; the original template remote is kept as `template`. | ✅ |
| R-DEV-11 | Commit all significant development locally (branch `develop`); push to `origin` only after finishing a feature/milestone or when explicitly asked. | ✅ (ongoing rule) |
| R-DEV-12 | Do not commit unwanted or sensitive files/info to GitHub: no `deploy.conf`, `.env*`, SSH keys/tokens, `.venv/`, `.vscode/`, caches, or real IP/hostname/username/remote paths in tracked docs (use placeholders). Review staged files before every commit. | ✅ (ongoing rule) |

## 3. Phase 0 — Boilerplate + Hello World on the remote Pi (current)

| ID | Requirement | Status |
| --- | --- | --- |
| R-P0-1 | Create minimal boilerplate code for UKUKHUMBULA (package, remote scripts, Makefile, tests, systemd template, docs). | ✅ |
| R-P0-2 | Print "Hello, World!" on the remote Raspberry Pi via SSH using the boilerplate (not on the laptop). | ✅ verified 2026-12-26 |
| R-P0-3 | The greeting line identifies where it ran (host / machine / Python / executable). | ✅ |
| R-P0-4 | Do not jump into e-ink application development yet; wait for the user's go-ahead. | ✅ |

**Verification record (2026-12-26):** `make run` synced to `<RPI_DIR>` on the Pi and
printed (host/path redacted in this tracked doc):

```text
Hello, World!
from host=<pi-host> machine=aarch64 python=3.13.5 executable=<RPI_DIR>/.venv/bin/python
```

Local `make test` → 4 passed; `make lint` → all checks passed.

## 4. Logging (running log, 7-day retention)

| ID | Requirement | Status |
| --- | --- | --- |
| R-LOG-1 | Every application run logs to a running log file in addition to console output. Default: `logs/ukukhumbula.log` inside the project directory. | ✅ |
| R-LOG-2 | The running log rotates automatically (daily at local midnight to `ukukhumbula.log.YYYY-MM-DD`) and keeps only the last **7 days**; older rotated logs are deleted automatically (6 daily backups + startup pruning of rotated files older than 7 days). | ✅ verified 2026-12-26 |
| R-LOG-3 | Log location is configurable: `--log-file PATH`, `UKK_LOG_FILE=/path/file.log`, or `UKK_LOG_DIR=/path/dir`. | ✅ |
| R-LOG-4 | Logs are runtime artifacts: `logs/` is git-ignored, excluded from rsync, never committed to GitHub, and must not contain secrets. | ✅ (ongoing rule) |

Verification record: pytest covers console+file logging, midnight rotation settings,
7-day pruning and handler replacement (9 tests pass locally); `make run` on the Pi
streamed timestamped log lines and created `logs/ukukhumbula.log` on the Pi.

## 5. Phase 1 — E-ink image display (planned; NOT started)

Confirmed so far:

| ID | Requirement | Status |
| --- | --- | --- |
| R-EINK-1 | Display images on an e-ink display connected to the Raspberry Pi. | 🚧 (details below TBD) |

Open questions — must be confirmed with the user before implementation:

- ❓ **Display hardware:** exact e-ink panel model, driver library, resolution
  (width × height), colour capability (B/W, B/W/Red, 7-colour, greyscale), connection
  (SPI HAT, etc.).
- ❓ **Image source:** where images come from and how they get to the Pi (local folder
  synced over rsync, URL download, phone/cloud upload, etc.).
- ❓ **When to refresh:** fixed interval, time of day, manual trigger, button, remote
  command, or a mix.
- ❓ **Image selection:** order (sequential, random, favourites/curated list) and
  whether position must persist across restarts.
- ❓ **Image processing:** crop/fit vs. letterbox, rotation, dithering/grayscale,
  handling of photo orientation/EXIF.
- ❓ **How it runs:** manually via `make run`, as a systemd service at boot, or both.
- ❓ **Control/monitoring:** any web page, API, buttons, or specific logging needs.
- ❓ **Pi details:** exact Pi model and Raspberry Pi OS version (Python 3.13.5 and
  aarch64 are known; connection details stay in local `deploy.conf`).

## 6. Constraints

- Build only confirmed requirements; ask/capture open questions before adding scope.
- Keep Pi-only dependencies out of the local venv so local tests stay portable.
- Never commit unwanted, generated or sensitive files/info: `deploy.conf`, `.env*`,
  `.venv/`, `.vscode/`, `.idea/`, caches, `__pycache__/`, `*.pyc`, `logs/`, `*.log`,
  build output, `uv.lock` (generated by uv), `.DS_Store`, SSH keys/tokens, or real IP
  addresses/hostnames/usernames/remote paths in tracked docs (use placeholders like
  `<pi-host>`, `<RPI_DIR>`). Review `git status` / staged files before every commit.
- Keep Python code compatible with Python 3.9+ (CI matrix: 3.9, 3.12, 3.14).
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
