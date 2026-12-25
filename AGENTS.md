# AGENTS.md — guide for OpenCode (and human contributors)

This is the living context document for **UKUKHUMBULA**. Read it together with
[`requirements.md`](requirements.md) before making any change. Both files are kept
up to date as development progresses — updating them is part of every task, not an
afterthought.

_Last updated: 2026-12-26_

## Project snapshot

- **Name:** UKUKHUMBULA — a personal, Python-based Raspberry Pi IoT project.
- **End goal:** display images on an e-ink display attached to the Raspberry Pi.
- **Current phase:** Phase 0 — minimal hello-world boilerplate, verified on the Pi
  over SSH. **Do not start e-ink/image development until the user confirms Phase 1
  scope and requirements.**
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
- Git workflow: commit every significant development locally on `develop` with a clear
  message; **push to `origin` only after finishing a feature/milestone, or when the
  user asks explicitly**. Local `develop` has no upstream yet — the first push is
  `git push -u origin develop`. Never push to `template`.
- Pi connection lives in local, git-ignored `deploy.conf` (template:
  `deploy.conf.example`). Read it locally when needed; **never copy its contents** (host/IP,
  username, port, remote directory) or any real IP/hostname/remote path/username into
  tracked docs, code, commits or logs stored in the repo — use placeholders such as
  `<pi-host>`, `<pi-user>`, `<RPI_DIR>`. Known local facts: passwordless key SSH works,
  Python 3.13.5, aarch64, `rsync` present.
- Local tooling: `uv` (manages `.venv` and Python), `pytest`, `ruff`, `make`.
- Local tests/lint never need the Pi: `make test`, `make lint`, `make format`.

## Commands cheat sheet

| Command | What it does |
| --- | --- |
| `make help` | List targets |
| `make install` | `uv sync --extra dev` (local dev env) |
| `make doctor` | Health check: tools, deploy.conf, SSH, Pi Python, debugpy, sudo, service |
| `make test` | Run pytest locally (no Pi) |
| `make lint` / `make format` | ruff check + format check / auto-format |
| `make run [ARGS=...]` | Sync to Pi + run `python -m ukukhumbula` there (logs Hello, World!) |
| `make run-local [ARGS=...]` | Run the same app on the Mac |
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
2. **No jumping ahead:** don't implement unrequested or unconfirmed features. Phase 1
   (e-ink) needs the user's go-ahead and answers to the open questions.
3. **Keep the living docs current:** after every meaningful change, update
   `requirements.md` (requirements, decisions, status, open questions) and this file
   (state, code map, progress log). Keep `README.md` and `llms.txt` consistent with
   real behaviour and commands.
4. **Be factual:** mark unverified things as TBD; record real outputs/checks. Don't
   claim a remote run unless you actually ran it.
5. **Verify before finishing:** run `make lint` and `make test`; for anything that runs
   on the Pi, run `make run` (or the relevant remote command) and report the real
   output. Use `make doctor` when SSH/Pi setup is in doubt.
6. **Git workflow & secrets:** commit all significant development (meaningful, verified
   changes) locally on `develop` with clear messages. **Push only after finishing a
   feature/milestone, or when the user explicitly asks** — and only to `origin`
   (`Ukukhumbula`), never to `template`. Record significant commits and pushes in the
   progress log below.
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

## Code map (current state)

- `src/ukukhumbula/__init__.py` — package docstring + `__version__ = "0.1.0"`.
- `src/ukukhumbula/__main__.py` — `python -m ukukhumbula` entry shim → `cli.cli()`.
- `src/ukukhumbula/cli.py` — `parse_args()` (`--name`, `--log-file`), `cli()`:
  sets up logging then calls `app.run()`.
- `src/ukukhumbula/app.py` — core logic: `greet(name)`, `runtime_info()`, `run(name)`
  (logs the greeting and `host=/machine=/python=/executable=` line).
- `src/ukukhumbula/logging_setup.py` — `setup_logging()`, `prune_old_logs()`,
  `log_file_from_env()`, `IsoUtcFormatter`, `LOG_FORMAT`, `LOG_RETENTION_DAYS = 7`
  (`backupCount = 6` daily backups), `UKK_LOG_FILE` / `UKK_LOG_DIR`.
- `tests/conftest.py` — autouse fixture closing logging handlers after each test.
- `tests/test_app.py`, `tests/test_cli.py`, `tests/test_logging_setup.py` — 12 pytest
  tests total (core logic, CLI output/log file, format, rotation config, 7-day
  pruning, handler replacement).
- `scripts/deploy.sh` — rsync laptop → Pi (exclusions) + `scripts/rpi/bootstrap.sh`.
- `scripts/remote.sh` — laptop-side runner: `run`, `script`, `python`, `debug`,
  `debug-script`, `logs`, `status`, `restart`, `stop`, `service-install`, `ssh`.
- `scripts/doctor.sh` — read-only health check.
- `scripts/rpi/python.sh` — runs Pi Python (project `.venv` if present, else system
  `python3`) with `PYTHONPATH=src`.
- `scripts/rpi/run.sh` — `python.sh -m ukukhumbula "$@"`.
- `scripts/rpi/debug.sh` — same under `debugpy` on `127.0.0.1:$DEBUG_PORT`.
- `scripts/rpi/bootstrap.sh` — creates `.venv --system-site-packages --without-pip`,
  prints interpreter.
- `scripts/rpi/install-service.sh` — renders/installs `deploy/ukukhumbula.service`.
- `deploy/ukukhumbula.service` — systemd template; currently `Type=oneshot` (hello
  world exits). Switch to `Type=simple` + restart policy when the app becomes a
  long-running service.
- `deploy.conf.example` — template; `deploy.conf` is local/git-ignored.
- `.github/workflows/ci.yml` — ruff + pytest on Python 3.9, 3.12, 3.14.
- `requirements.md`, `AGENTS.md`, `README.md`, `llms.txt`.

## Conventions

- Ruff: line length 100, target py39, lint rules `E,F,I,UP,B,SIM`.
- Tests: `tests/`, `pythonpath = ["src"]`, run with `uv run pytest -q`.
- Package lives in `src/ukukhumbula/`; console entry point
  `ukukhumbula = "ukukhumbula.cli:cli"`.
- No runtime dependencies yet (Phase 0).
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
- **Next:** wait for the user to confirm Phase 1 (e-ink) requirements from
  `requirements.md`; do not start e-ink work before that.
