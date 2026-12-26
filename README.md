# UKUKHUMBULA (Memorias3)

A personal Python e-ink photo frame for the **Raspberry Pi**: it shows a startup
banner, rotates photos from a local SQLite-backed library on a Waveshare e-Paper
display, and provides a built-in hostname web UI for controls, uploads and settings.

This repository README is for **developers/contributors**. End-user documentation
ships separately inside every release package.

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
- **Release zip contents:** `install.sh`, `wheel/ukukhumbula-<version>-...whl`,
  `memorias3` service CLI, `config.ini`, and `README.md` copied from `USER_GUIDE.md`.
- **Installer behavior:** prompts for the Waveshare display type on a fresh install,
  installs apt packages + pinned Waveshare driver/decoders + wheel, initializes the
  photo library, installs/enables `memorias3.service` with `CAP_NET_BIND_SERVICE` and
  sudoers restart permissions, writes `/opt/memorias3/version.txt`, stores the wheel in
  `/opt/memorias3/wheels/`, removes `/tmp/memorias3-installer` when it is not the
  shell's current directory (and instructs removing `/tmp/memorias3-installer` +
  `/tmp/memorias3-rpi.zip` after install), and creates
  `~/memorias3 -> /opt/memorias3`. Reinstall preserves `config.ini`, `photos/`, `data/`
  and `logs/`; `memorias3 uninstall [--purge]` is available.
- **CI (`.github/workflows/ci.yml`):** lint + pytest on every push/PR, Python 3.14.

## Project layout

```text
src/ukukhumbula/     app, CLI, display driver adapter, banner, slideshow, web UI/API,
                     SQLite library, uploader, heartbeat, sleep scheduling
assets/fonts/        bundled Alkatra font (+ OFL)
config.ini           app-level display/slideshow/web/heartbeat config
deploy/              memorias3 systemd unit template
packaging/           release-zip install.sh and memorias3 CLI
scripts/rpi/         Pi-side scripts used by the remote Makefile workflow
scripts/             deploy/remote/doctor/package scripts
tests/               pytest suite (runs locally on macOS/Linux)
USER_GUIDE.md        end-user guide (packaged as README.md inside the release zip)
```

## License

MIT — see [`LICENSE`](LICENSE).
