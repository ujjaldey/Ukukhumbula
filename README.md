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
2026-12-26T10:00:00.000Z INFO     ukukhumbula [12345] app:run:29 - Hello, World!
2026-12-26T10:00:00.000Z INFO     ukukhumbula [12345] app:run:30 - from host=<pi-hostname> machine=aarch64 python=3.13.5 executable=<RPI_DIR>/.venv/bin/python
2026-12-26T10:00:00.000Z INFO     ukukhumbula [12345] app:run:31 - display=epd5in65f size=600x448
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
- **Pi:** any Raspberry Pi on the same network, running Raspberry Pi OS / Debian with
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
# Waveshare driver module under `waveshare_epd` (e.g. epd5in65f, epd7in5_V2, epd7in5b_V2)
driver = epd5in65f
# Panel resolution in pixels (from the Waveshare wiki / driver)
width = 600
height = 448
```

- The default (development) panel is **`epd5in65f`**, 600×448.
- To use any other Waveshare e-Paper panel, set `driver` to its module name under
  `waveshare_epd` and set `width`/`height` to the panel's resolution, then run
  `make install-deps` again. The installer reads `config.ini`, checks whether that
  driver is already installed in `.deps/` (skips the download if so, otherwise
  fetches the pinned Waveshare library), and verifies that the driver module exists
  and its resolution (`EPD_WIDTH`×`EPD_HEIGHT`) matches `width`×`height`.
  Re-running the installer after switching the display is expected.
- The app loads `config.ini` at startup and logs the selected panel
  (`display=<driver> size=<width>x<height>`). Use `--config PATH` or
  `UKK_CONFIG=/path/config.ini` to point to a different config file.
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
  panel driver at that commit).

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

_Status:_ hardware, configurable display selection and dependencies are ready on the
Pi; the image display behaviour in the app is still to be built (open questions are
tracked in [`requirements.md`](requirements.md)).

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
| `make install-deps` | Sync to the Pi and install e-Paper system packages + Waveshare driver (`.deps/`) |
| `make doctor` | Check tools, config, SSH, Pi Python, Pillow/numpy/spidev/gpiozero, Waveshare driver, SPI, debugpy, sudo, service |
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
`.idea/`, `tests/`, caches, `deploy.conf`, `.env*`, `.DS_Store`, and `logs/` (so the
Pi keeps its installed driver deps and its own running log).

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
  cli.py            argparse (--name, --config, --log-file), cli() entry point
  app.py            core logic: greet(), runtime_info(), run() (logs greeting + display info)
  config.py         load_config(): reads [display] driver/width/height from config.ini
  logging_setup.py  console + daily rotating file log, ISO-8601 UTC format, 7-day retention
tests/
  conftest.py       shared fixture: closes logging handlers after each test
  test_app.py       tests for greet(), runtime_info(), run()
  test_cli.py       tests for CLI arguments, config flag and log-file output
  test_config.py    config.ini loading, defaults and validation tests
  test_logging_setup.py  format, rotation settings, 7-day pruning, handler replacement
config.ini          app config: [display] driver (epd5in65f), width (600), height (448)
logs/               runtime running log (git-ignored, not synced)
scripts/
  deploy.sh         rsync to Pi + bootstrap
  remote.sh         laptop-side commands (run, script, python, install-deps, debug, logs, service-install, ssh, ...)
  doctor.sh         read-only health check (includes e-Paper deps, driver, SPI)
  rpi/              scripts that run on the Pi:
    env.sh          shared helper: resolves $PYTHON and adds src/ + .deps/ to PYTHONPATH
    python.sh       sources env.sh, runs the Pi's Python
    run.sh          python.sh -m ukukhumbula
    debug.sh        python.sh under debugpy
    install-deps.sh reads config.ini, installs pinned Waveshare driver into .deps/ if needed, verifies driver + resolution
    bootstrap.sh    creates the venv, prints the interpreter
    install-service.sh  renders and installs the systemd unit
.deps/              Pi-only installed Python deps (Waveshare library; git-ignored, not synced)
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
- **Never commit anything unless the user explicitly asks — ask the user before
  committing.** When approved, commit locally on `develop` with a clear message.
- Pushes go to `origin` only after a feature/milestone is finished, or when explicitly
  requested (and only to `origin`, never `template`).
- Never commit secrets, local-only files, IDE config or **generated/runtime artifacts**
  (`deploy.conf`, `.env*`, SSH keys/tokens, `.idea/`, `logs/`, `.venv/`, `.deps/`,
  `__pycache__/`, caches, `.DS_Store`, `uv.lock`) or real IPs/hostnames/remote paths
  in tracked docs.

## Roadmap

Phase 0 (hello world on the Pi over SSH) is done. Phase 1 (e-ink image display) has
started: the display hardware is confirmed (Waveshare 5.65inch e-Paper Module (F),
600×448, 7 colours) and the dependency install (`make install-deps`) is verified on the
Pi. The app behaviour is next — image source, refresh timing, selection and processing
are still open in [`requirements.md`](requirements.md).

## License

[MIT](LICENSE) © 2026 Ujjal Dey. Boilerplate adapted from
[Raspberry-PI-Remote-Development](https://github.com/ujjaldey/Raspberry-PI-Remote-Development).
