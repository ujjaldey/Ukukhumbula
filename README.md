# UKUKHUMBULA

A personal Python-based Raspberry Pi IoT project that will display images on an
e-ink display. **Current phase: hello-world boilerplate** — write and test the code
on your Mac, sync it over SSH, and run it on the Raspberry Pi.

- **Requirements (up to date):** [`requirements.md`](requirements.md)
- **Guide for OpenCode / contributors:** [`AGENTS.md`](AGENTS.md)

## What it does right now

`make run` copies the project to the Pi over SSH, runs `python -m ukukhumbula` with
the Pi's own Python, and logs:

```text
2026-12-26T10:00:00.000Z INFO     ukukhumbula [12345] app:run:27 - Hello, World!
2026-12-26T10:00:00.000Z INFO     ukukhumbula [12345] app:run:28 - from host=<pi-hostname> machine=aarch64 python=3.13.5 executable=<RPI_DIR>/.venv/bin/python
```

(Real values are filled in at runtime; your Pi's connection details stay in the local,
git-ignored `deploy.conf`.) The same lines are also written to the running log file
(`logs/ukukhumbula.log`) — see [Logging](#logging).

That is the Phase 0 goal: prove the laptop → Pi remote-development loop works before
any e-ink feature work starts.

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

- `scripts/deploy.sh` rsyncs the project to the Pi (changed files only) and prepares
  the virtualenv on the Pi.
- `scripts/remote.sh` is the laptop-side runner (`run`, `script`, `python`, `debug`,
  `logs`, `service-install`, `ssh`, ...).
- `scripts/rpi/*.sh` are the small scripts that run on the Pi itself.
- `scripts/doctor.sh` checks tools, `deploy.conf`, SSH, the Pi's Python and more.

## Requirements

- **Laptop:** `bash`, `ssh`, `rsync`, `make`, `git`, and [`uv`](https://docs.astral.sh/uv/).
- **Pi:** any Raspberry Pi on the same network, running Raspberry Pi OS with SSH key
  login, `rsync`, and Python 3.9+ (the current Pi runs Python 3.13.5).
- **Optional:** `debugpy` on the Pi for `make debug`, passwordless `sudo` for
  `make service-install`.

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
make install    # uv sync --extra dev (pytest, ruff)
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
| `make run [ARGS=...]` | Sync to the Pi, then run `python -m ukukhumbula` there in the foreground |
| `make run-local [ARGS=...]` | Run the app on the laptop with the laptop's Python |
| `make run-remote [ARGS=...]` | Run the already-deployed code on the Pi (no sync) |
| `make deploy` | Sync code to the Pi over SSH and prepare its virtualenv |
| `make script ARGS="path.py"` | Run a project `.py` file on the Pi (no sync) |
| `make python ARGS="--version"` | Run the Pi's Python directly |
| `make debug [ARGS=...]` | Sync, start the app under debugpy on the Pi, wait for a debugger |
| `make debug-script ARGS="path.py"` | Same, for any `.py` file in the project |
| `make doctor` | Check tools, config, SSH, Pi Python, debugpy, sudo, service |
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
the Pi too. Not copied: `.venv/`, `__pycache__/`, `.git/`, `.github/`, `.idea/`,
`tests/`, caches, `deploy.conf`, `.env*`, `.DS_Store`, and `logs/` (so the Pi keeps its
own running log).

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

## Engineering standards (24×7)

- **Python best practices & PEP 8:** enforced by `ruff` (line length 100, rules
  `E,F,I,UP,B,SIM`); type hints and docstrings on public functions; Python 3.9+
  compatible; stdlib preferred, minimal dependencies.
- **Modular layout:** single-responsibility modules — `cli.py` (argument parsing and
  entry point), `app.py` (core logic: `greet()`, `runtime_info()`, `run()`),
  `logging_setup.py` (logging config, rotation, retention), `__main__.py` (module
  entry). Tests mirror modules; shared fixtures live in `tests/conftest.py`.
- **DRY:** no duplicated logic or copy-pasted tests; shared helpers and fixtures
  (for example one shared log formatter for console and file).
- **Efficient for 24×7 on a Raspberry Pi:** low CPU and memory — no busy-wait loops
  (wait on events/sleeps), bounded state (no unbounded lists/caches/history), close
  files/images/handles with context managers, no leaked handlers or threads, lazy
  imports of heavy libraries, lazy `%s` log formatting.
- Full rules are in [`AGENTS.md`](AGENTS.md) and tracked as `R-CODE-1..5` in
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
make logs              # journalctl -u ukukhumbula -f on the Pi
make status
make restart
make stop
```

The current unit (`deploy/ukukhumbula.service`) is a `Type=oneshot` service because
the hello-world app logs its greeting and exits. Switch it to `Type=simple` (with a
restart policy) once the app becomes a long-running service. To remove the unit:

```bash
./scripts/remote.sh ssh 'sudo systemctl disable --now ukukhumbula && sudo rm /etc/systemd/system/ukukhumbula.service && sudo systemctl daemon-reload'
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
| Anything else | Run `make doctor` first; it checks each piece one by one |

## Project layout

```text
src/ukukhumbula/
  __init__.py       package metadata / version
  __main__.py       `python -m ukukhumbula` entry point
  cli.py            argparse (--name, --log-file), cli() entry point
  app.py            core logic: greet(), runtime_info(), run()
  logging_setup.py  console + daily rotating file log, ISO-8601 UTC format, 7-day retention
tests/
  conftest.py       shared fixture: closes logging handlers after each test
  test_app.py       tests for greet(), runtime_info(), run()
  test_cli.py       tests for CLI arguments and log-file output
  test_logging_setup.py  format, rotation settings, 7-day pruning, handler replacement
logs/               runtime running log (git-ignored, not synced)
scripts/
  deploy.sh         rsync to Pi + bootstrap
  remote.sh         laptop-side commands (run, script, python, debug, logs, service-install, ssh, ...)
  doctor.sh         read-only health check
  rpi/              scripts that run on the Pi:
    python.sh       runs the Pi's Python (venv if present, else system python3)
    run.sh          python.sh -m ukukhumbula
    debug.sh        python.sh under debugpy
    bootstrap.sh    creates the venv, prints the interpreter
    install-service.sh  renders and installs the systemd unit
deploy/
  ukukhumbula.service  systemd unit template (oneshot for now)
.github/workflows/ci.yml  ruff + pytest on Python 3.9, 3.12, 3.14
deploy.conf.example   copy to deploy.conf and edit
deploy.conf           local Pi settings, git-ignored (never committed)
AGENTS.md             living guide for OpenCode and contributors
requirements.md       living requirements document
README.md
llms.txt              short project summary for LLM tools
Makefile
pyproject.toml        (uv.lock is generated locally by uv, git-ignored, never committed)
LICENSE               MIT
```

## Git workflow

- `origin` is this project's repository: `git@github.com:ujjaldey/Ukukhumbula.git`.
  The original template is kept as the `template` remote for reference.
- Significant development is committed locally on `develop` as it happens.
- Pushes go to `origin` only after a feature/milestone is finished, or when explicitly
  requested. First push: `git push -u origin develop`.
- Never commit secrets, local-only files, IDE config or **generated/runtime artifacts**
  (`deploy.conf`, `.env*`, SSH keys/tokens, `.idea/`, `logs/`, `.venv/`, `__pycache__/`,
  caches, `.DS_Store`, `uv.lock`) or real IPs/hostnames/remote paths in tracked docs.

## Roadmap

Phase 0 (hello world on the Pi over SSH) is done. Phase 1, the e-ink image display
application, is planned but **not started** — its open questions and confirmed
requirements are tracked in [`requirements.md`](requirements.md).

## License

[MIT](LICENSE) © 2026 Ujjal Dey. Boilerplate adapted from
[Raspberry-PI-Remote-Development](https://github.com/ujjaldey/Raspberry-PI-Remote-Development).
