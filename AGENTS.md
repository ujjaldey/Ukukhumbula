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
| `make run [ARGS=...]` | Sync to Pi + run `python -m ukukhumbula` there (prints Hello, World!) |
| `make run-local [ARGS=...]` | Run the same app on the Mac |
| `make run-remote [ARGS=...]` | Run last-deployed code on the Pi (no sync) |
| `make deploy` | Sync code to the Pi + prepare its venv (no run) |
| `make script ARGS="path.py"` | Run a project `.py` file on the Pi (no sync) |
| `make python ARGS="..."` | Run the Pi's Python directly |
| `make debug [ARGS=...]` | Sync + debugpy on Pi + SSH tunnel, waits for attach |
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
     SSH keys, tokens, passwords, certificates, `.venv/`, `.vscode/`, `.idea/`, caches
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
   Put hardware/vendor imports behind lazy imports inside the hardware/display layer
   when that layer exists.
9. **Keep scripts/terminal-friendly:** plain `bash` + `make`, no IDE requirement. Update
   `Makefile` help text whenever targets change.
10. **Paused draft:** `git stash list` has `stash@{0}` — "wip: e-ink app draft (paused;
    hello-world boilerplate first)". It was written before the user asked to stop and
    do hello-world first. Treat it as unapproved reference only; don't restore it
    without the user's explicit request.

## Code map (current state)

- `src/ukukhumbula/app.py` — `greet(name="World") -> str`, `runtime_info()`,
  `parse_args()`, `cli()`: configures logging, logs `Hello, World!` and a second line
  with `host=`, `machine=`, `python=`, `executable=`. `--name NAME` changes the
  greeting; `--log-file PATH` changes the running log location.
- `src/ukukhumbula/logging_setup.py` — **running log**: console + daily rotating file
  (`logs/ukukhumbula.log` by default; `UKK_LOG_FILE` / `UKK_LOG_DIR`). Rotates at
  local midnight, keeps 7 days (`LOG_RETENTION_DAYS = 7`, `backupCount = 6` daily
  backups) and `prune_old_logs()` deletes rotated files older than 7 days at startup.
- `src/ukukhumbula/__main__.py` — `python -m ukukhumbula` entry point.
- `src/ukukhumbula/__init__.py` — package docstring + `__version__ = "0.1.0"`.
- `tests/test_app.py`, `tests/test_logging_setup.py` — 9 pytest tests total (greet,
  CLI logging, rotation config, 7-day pruning, handler replacement).
- `scripts/deploy.sh` — rsync laptop → Pi (exclusions), runs `scripts/rpi/bootstrap.sh`,
  regenerates `.vscode/launch.json`.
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
  world exits). Change to `Type=simple` + restart policy when the app becomes a
  long-running service.
- `deploy.conf.example` — template; `deploy.conf` is local/git-ignored (do not edit
  the local one unless the Pi connection changes).
- `editors/vscode/` + generated `.vscode/` (git-ignored).
- `.github/workflows/ci.yml` — ruff + pytest on Python 3.9, 3.12, 3.14.
- `requirements.md`, `AGENTS.md`, `README.md`, `llms.txt`.

## Conventions

- Ruff: line length 100, target py39, lint rules `E,F,I,UP,B,SIM`.
- Tests: `tests/`, `pythonpath = ["src"]`, run with `uv run pytest -q`.
- Logging: all app output goes through `logging` using `ukukhumbula.logging_setup`
  (`setup_logging()` once in `cli()`); loggers named `ukukhumbula` / `ukukhumbula.*`.
  Never write ad-hoc log files elsewhere — the running log must stay daily-rotated
  with 7-day retention. `logs/` is git-ignored and excluded from rsync.
- Package lives in `src/ukukhumbula/`; entry point `ukukhumbula = "ukukhumbula.app:cli"`.
- No runtime dependencies yet (Phase 0).
- `uv.lock` is generated by `uv`; it is git-ignored and never committed (it stays in
  the local working copy and is regenerated by `uv sync` / `uv lock`).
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
  package renamed to `ukukhumbula`, hello-world `app.py`, 4 tests, renamed scripts and
  oneshot service unit, trimmed Makefile, new AGENTS.md / requirements.md / README /
  llms.txt. `make lint` and `make test` pass locally (4 passed).
- **2026-12-26 — verified on Pi:** `make run` synced to `<RPI_DIR>` on the Pi and printed
  (host/path redacted in this tracked doc):
  ```text
  Hello, World!
  from host=<pi-host> machine=aarch64 python=3.13.5 executable=<RPI_DIR>/.venv/bin/python
  ```
- **2026-12-26 — git remotes & policy:** `origin` now points to
  `git@github.com:ujjaldey/Ukukhumbula.git` (empty, reachable over SSH); the template
  remote was renamed to `template`. Unset the old upstream on `develop`; first push
  will be `git push -u origin develop`.
- **2026-12-26 — running log:** Added `logging_setup.py` (console + daily rotating
  file `logs/ukukhumbula.log`, midnight rotation, 7-day retention, automatic pruning
  of older rotated logs, `UKK_LOG_FILE`/`UKK_LOG_DIR`/`--log-file`) and
  `tests/test_logging_setup.py`. `make lint` clean, `make test` → 9 passed. `make run`
  on the Pi streamed timestamped log lines and wrote `logs/ukukhumbula.log` on the Pi.
  `logs/` is git-ignored and excluded from rsync; `.gitignore` now covers keys, logs,
  generated artifacts and `uv.lock` (untracked via `git rm --cached`, kept locally).
- **2026-12-26 — secrets/generated-files pass:** Removed real Pi IP/hostname/remote
  path from tracked docs (they live only in local `deploy.conf`), expanded `.gitignore`
  for keys, logs and generated artifacts, verified the staged file list contains only
  hand-written source, scripts, tests and docs. Committed the Phase 0 boilerplate +
  running log + living docs as the initial commit on `develop` (not pushed yet, per
  the push policy).
- **Next:** wait for the user to confirm Phase 1 (e-ink) requirements from
  `requirements.md`; do not start e-ink work before that.
