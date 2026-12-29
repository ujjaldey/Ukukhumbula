# Memorias3 (Ukukhumbula) — User Guide

Memorias3 turns a Raspberry Pi and a Waveshare e-Paper display into a photo frame.
It shows your photos as a slideshow, with a built-in web page for controls, uploads
and settings.

## What you need

- **64-bit Raspberry Pi** (including **Pi Zero 2 W**) running **Raspberry Pi OS 64-bit**
  (`aarch64`; generic 64-bit Debian works too), SPI enabled, and internet access during
  installation.
- **Not supported:** 32-bit Raspberry Pi OS / 32-bit-only Pi models (Pi Zero, Pi Zero W)
  — the installer requires 64-bit Raspberry Pi OS.
- Waveshare e-Paper display connected to the Raspberry Pi.
- The latest `memorias3-<version>-rpi.zip` package from GitHub Releases (see
  **Downloading the latest package** below).

Enable SPI and add your user to the SPI/GPIO groups first:

```bash
sudo raspi-config   # Interface Options -> SPI -> Yes, then reboot
sudo usermod -aG spi,gpio "$USER"   # then log out/in or reboot
```

## Downloading the latest package

Download the latest release from GitHub:
<https://github.com/ujjaldey/Ukukhumbula/releases/latest>

Or directly on the Pi (public repository, no auth needed):

```bash
LATEST_URL=$(curl -fsSL https://api.github.com/repos/ujjaldey/Ukukhumbula/releases/latest \
  | python3 -c "import json,sys; print(next(a['browser_download_url'] for a in json.load(sys.stdin)['assets'] if a['name'].endswith('-rpi.zip')))")
curl -fL -O "$LATEST_URL"
```

`curl -O` saves it in your current directory with its real name, e.g.
`memorias3-0.0.6-rpi.zip`.

For a specific version, download its asset directly into the current directory:

```bash
curl -fL -O https://github.com/ujjaldey/Ukukhumbula/releases/download/0.0.2/memorias3-0.0.2-rpi.zip
```

GitHub CLI also works (no hardcoded version):

```bash
gh release download -R ujjaldey/Ukukhumbula -p "memorias3-*-rpi.zip"
```

If you download on another computer, copy the zip to the Pi with `scp`.

## Install

Extract the downloaded package to a temporary directory under `/tmp` (so
`~/memorias3` is free for the convenience symlink) and run the installer:

```bash
unzip memorias3-0.0.6-rpi.zip -d /tmp/memorias3-installer   # replace with your version
cd /tmp/memorias3-installer
bash memorias3-installer
cd -
rm -rf /tmp/memorias3-installer memorias3-0.0.6-rpi.zip
```

The startup banner's last line shows the installed version (`Version <version>`), and the web
UI footer shows the same version next to the copyright/year.

The installer creates `~/memorias3 -> /opt/memorias3`. Because your shell is inside
`/tmp/memorias3-installer`, it keeps that folder (so your shell stays valid) and prints
the cleanup command; leave it with `cd -` and remove the folder and downloaded zip.

If `/tmp/memorias3-installer` still exists after installation, you can safely delete it
along with the downloaded zip (`memorias3-<version>-rpi.zip`), for example:

```bash
cd -
rm -rf /tmp/memorias3-installer memorias3-0.0.6-rpi.zip
```

The installer uses a fixed-screen bordered terminal dashboard (progress bar, current
step, elapsed time and a single status line), shows a success/failure box at the end
with a **Reboot now? [y/N]** prompt, and prints an **Available commands** table covering
service, uploader, uninstaller and reinstall commands. It asks for your configuration
on a fresh install (press Enter to accept defaults):

- **Waveshare display type** (default `epd7in3e` 800×480; common panels including
  `epd5in65f` 600×448, or Custom driver/resolution — custom prompts default to
  `epd7in3e`, 800, 480)
- **Color mode** (default `auto`; `auto`/`mono`/`bwr`/`color`/`gray4`)
- **Web UI bind host** (`0.0.0.0`), **port** (`80`), **hostname**
  (default blank = auto `<hostname>.local`, shown in the prompt)
- **Heartbeat status LED** (default enabled `Y`) and GPIO pin (`22`)
- **Photos folder** (`photos`) and **database path** (`data/ukukhumbula.db`)

Every prompt shows its default in brackets; pressing Enter accepts it.

It then:

1. Checks SPI/group preflight and installs only missing system packages (Python venv,
   Pillow, numpy, spidev, gpiozero, ca-certificates).
2. Installs the memorias3 wheel, the pinned Waveshare e-Paper driver (bundled offline
   for standard menu panels; custom drivers fetch with retries/CDN fallback), `qrcode`
   and optional HEIC/RAW decoder wheels for 64-bit ARM (if a decoder wheel is
   unavailable it is skipped cleanly).
3. Creates `/opt/memorias3` with your generated `config.ini`, an empty `photos/` folder
   and the SQLite database.
4. Installs the **`memorias3`** systemd service, enables auto-start on boot, and starts
   it.
5. Installs the `memorias3` command for managing the service, removes the extracted
   installer folder (`/tmp/memorias3-installer`) when safe (never while your shell is
   inside it), and creates a convenience symlink **`~/memorias3 -> /opt/memorias3`**.
6. Writes the installed version to **`/opt/memorias3/version.txt`**, keeps the wheel
   at **`/opt/memorias3/wheels/ukukhumbula-<version>-py3-none-any.whl`** (also reachable
   via `~/memorias3/wheels/`), and keeps this user guide at
   **`/opt/memorias3/README.md`** (also `~/memorias3/README.md`).

## Installed scripts

Helper commands live directly in `/usr/local/bin/` (available on PATH):

```bash
memorias3-uploader /path/to/photo.jpg   # upload/convert photos
memorias3-installer                     # reinstall/repair using installed wheel
memorias3-uninstaller                   # same as: memorias3 uninstall
```

`memorias3-uploader` uses `/opt/memorias3/config.ini` automatically; pass `--config`
or `--recursive`/`--overwrite`/`--fresh`/adjustment options as needed. It detects the
configured panel automatically (EPD7IN3E -> 6-color E6, EPD5IN65F -> 7-color, B/W and
B/W/Red panels -> mono/BWR, custom drivers from their source); you only choose the
display once during installation/config. Converted photos are saved as **full-colour
JPEG** files resized to the panel (the display driver handles palette quantization).
Running `memorias3-uploader` with no path in a terminal opens an interactive bordered
setup wizard that asks for:

- **Input path** (photo file or folder)
- **Include subfolders recursively?** (when the input is a folder)
- **Upload mode:** `Append` (keep existing photos; collisions use `_2`, `_3`, ...),
  `Overwrite` (replace matching filenames), or `Fresh` (delete **all** existing photos
  and photo database entries, keep settings, then upload fresh; asks for confirmation)
- **Brightness / Contrast / Sharpness / Saturation** factors (defaults `1.10` /
  `1.20` / `1.30` / `1.30`; up to two decimals; `1.00` = unchanged, `1.10` = +10%,
  `0.90` = -10%)

The setup screen and upload TUI show the **Output** folder (default
`/opt/memorias3/photos` from the installed config); the upload header/summary also
show Source, Display, Mode, Recursive and the selected Brightness/Contrast/Sharpness/
Saturation values. Relative `photos_dir` / `db_path`
values in `config.ini` are resolved relative to the config file's directory, so running
`memorias3-uploader` from anywhere always writes to `/opt/memorias3/photos` and
`/opt/memorias3/data/ukukhumbula.db`.

## Service commands

```bash
memorias3 status     # show service status
memorias3 start      # start the service
memorias3 stop       # stop the service
memorias3 restart    # restart the service
memorias3 logs       # follow logs (Ctrl-C to exit)
memorias3 enable     # enable auto-start on boot
memorias3 disable    # disable auto-start and stop
```

Equivalent systemd commands:

```bash
sudo systemctl status memorias3
sudo systemctl start memorias3
sudo systemctl stop memorias3
sudo systemctl restart memorias3
journalctl -u memorias3 -f
```

## Using Memorias3

- Open the web UI by hostname:
  **`http://<hostname>.local/`** (for example `http://raspberrypi.local/`; default
  port 80, no port suffix needed).
  The QR code on the startup banner opens this same URL.
- **Footer:** shows the installed Memorias3 version next to the copyright/year.
- **Status:** six status cards in a responsive 3/2/1-column layout (Current photo with
  a compact thumbnail, Slideshow, Photos, Display, Sleep window, Uptime), with equal
  card heights. Clicking the **Current photo** card opens the same photo details modal
  as List Photos (with **Show now** disabled). The slideshow status refreshes every 3s and shows
  lifecycle statuses: **Initiating** (banner/startup), **Loading** (loading the photo
  and refreshing the e-paper screen), **Displaying** (photo shown; also while paused),
  **Sleeping** (app sleep mode/window), **Terminating** (interruption/cleanup) and
  **Offline** (app not running/unreachable); while displaying it shows a live 1s
  countdown to the next photo using the same duration format as the Favorites-only
  button, e.g. `Displaying · next in 1m` / `Displaying · next in 45s`; when paused the
  countdown freezes as `Displaying · next in ...`); Uptime shows `1y 5d 25h 5m`-style
  years/days/hours/minutes without seconds once over an hour (under an hour includes
  seconds), slideshow controls disabled while
  an image is loading/refreshing (Previous, Pause/Resume, Next,
  Sleep now, Wake up now, **Favorites only** — its label shows the configured
  favorites-only duration in hours, default 6h**) and photo history (click any history
  thumbnail to open its photo-details modal with the same actions as List Photos;
  Show now is disabled for the currently displayed photo). **Favorites only** shows only visible favorite
  photos for the configured duration (countdown on the button; click again resets the
  timer), then reverts to the normal slideshow. It is in-memory only (not persisted
  across app restarts).
- **Uploader CLI (`memorias3-uploader`):** on a terminal it shows a bordered TUI with a
  progress bar, current file, output folder, mode, elapsed time, summary and a list of
  all failed filenames; piped/non-TTY output remains the plain text report. Each file is
  processed in its own isolated worker process (low-memory safety on Pi Zero 2 W); a
  killed/out-of-memory or failed image is reported and the batch continues with the
  remaining photos. Non-interactive usage supports `--recursive`, `--overwrite`,
  `--fresh`, and the four image adjustment flags (defaults Brightness `1.10` /
  Contrast `1.20` / Sharpness `1.30` / Saturation `1.30`; up to two decimals; `1.00` =
  unchanged). Photos
  are colour-managed to sRGB, center-cropped/resized to the panel, enhanced in the
  script order (saturation -> brightness -> contrast -> optional sharpness) and saved
  as **full-colour JPEG** files.
- **Upload Photos:** drag/drop or choose photos; the same options as the uploader CLI
  are available: Brightness / Contrast / Sharpness / Saturation sliders (defaults
  `1.10` / `1.20` / `1.30` / `1.30`, up to two decimals; `1.00` = unchanged), upload
  mode **Append** (default, keeps existing photos and
  adds `_2`/`_3` on collisions), **Overwrite** (replaces matching filenames), or
  **Fresh start** (confirmation modal, then deletes all existing photos and DB photo
  entries before uploading; settings are preserved). The upload card shows the Output
  folder (`/opt/memorias3/photos` on the Pi) and the final progress text summarizes
  uploaded/skipped/failed counts. Supported formats include JPG, PNG, WEBP, HEIC/HEIF
  and RAW/DNG; converted photos are saved as **full-colour JPEG** resized to the panel.
  Vertical photos and photos too small in both dimensions are skipped with a message.
  Each web upload runs in an isolated per-file worker process with the same failure/
  OOM reporting and timeout as the CLI uploader, and the backend accepts `fresh=1` on
  `/api/upload` for fresh-reset parity.
  **Cancel upload** aborts the active upload cleanly, keeps completed files and the
  current selection; CLI Ctrl-C/SIGTERM does the same and shows an interrupted summary.
- **List Photos:** search/paginate photos (up to 60 per page in a responsive 3/4/6-column
  grid), open a photo for details, mark favorites, hide/unhide photos, click
  **Show now**, or permanently **Delete photo** (Bootstrap confirmation modal; deletes
  both the photo file and its database record).
- **Settings:** configure the startup banner, sleep schedule, slide interval,
  **Slideshow order** (Bootstrap dropdown: Fair random / Random / Sequential filename
  A–Z / Newest first), **Favorites-only duration** (in hours; decimals supported, e.g.
  `0.5` = 30 minutes), and photo history limit.

## Files and configuration

| Path | Purpose |
| --- | --- |
| `~/memorias3` | Convenience symlink to `/opt/memorias3` |
| `/opt/memorias3/README.md` | Installed user guide (copy of this document) |
| `/opt/memorias3/version.txt` | Installed version (`x.y.z`) |
| `/opt/memorias3/wheels/` | Installed wheel file (`ukukhumbula-<version>-py3-none-any.whl`) |
| `/usr/local/bin/memorias3-installer`, `memorias3-uploader`, `memorias3-uninstaller` | Installed helper commands |
| `/opt/memorias3/config.ini` | App config: display driver/size/color mode, photo folder, database path, web host/port/hostname, heartbeat LED |
| `/opt/memorias3/photos/` | Uploaded/display-ready photos |
| `/opt/memorias3/data/ukukhumbula.db` | Photo metadata and user settings |
| `/opt/memorias3/logs/` | Rotating application logs |

`/opt/memorias3/config.ini` is the user-editable configuration file. You can change
any parameter there — display driver/size/color mode, web `host`/`port`/`hostname`
(port 80 is the default and works because the service is granted
`CAP_NET_BIND_SERVICE`; change `port` and include `:port` in the URL if needed),
heartbeat pin, and paths — then apply with:

```bash
memorias3 restart
```

Note: edits to a source checkout's `config.ini` do not change the installed service;
the installed service always reads `/opt/memorias3/config.ini`. Re-running `memorias3-installer`
prompts for the config values again with **your existing `/opt/memorias3/config.ini`
values pre-filled as defaults** — press Enter to keep each current value, or type a
new one to change it.

## Troubleshooting

- **`sudo: unable to resolve host <hostname>`:** the installer adds
  `127.0.1.1 <hostname>` to `/etc/hosts` automatically. To fix manually:
  `echo "127.0.1.1 $(hostname)" | sudo tee -a /etc/hosts`.
- **`/dev/spidev0.0` not found:** enable SPI with `sudo raspi-config` and reboot.
- **No photos / "No photos found":** upload photos through the web UI or copy
  display-ready JPEG photos (resized to the panel resolution) into
  `/opt/memorias3/photos/`.
- **Web UI not reachable by hostname:** ensure mDNS/Avahi is working or use the Pi's
  IP address; check `hostname` in `/opt/memorias3/config.ini`.
- **See errors:** `memorias3 logs` or `/opt/memorias3/logs/ukukhumbula.log`.

## Reinstall and persistence

Re-running the installer (a newer release zip) keeps your existing
`/opt/memorias3/config.ini` values by pre-filling them as the prompt defaults (press
Enter to accept each existing value; type a new value to change it), preserving
comments and all other settings, along with `photos/`, `data/` (SQLite photo
library/settings) and `logs/`. If the service is running it is stopped first (releasing
the e-Paper GPIO/SPI pins for driver verification), then the installer updates the
installed app, `.venv`, `.deps`, wheel, `version.txt`, and restarts the service.

## Uninstall

```bash
memorias3 uninstall          # removes app/service/CLI/sudoers entry; keeps config, photos, data, logs
memorias3 uninstall --purge  # removes everything including photos/data/logs + ~/memorias3
```

`memorias3 uninstall` asks for confirmation (add `--yes` to skip). The normal
uninstall keeps `/opt/memorias3/config.ini`, `photos/`, `data/` and `logs/` so a later
reinstall restores your frame with the same photos/settings. `--purge` deletes the
whole `/opt/memorias3` directory and the `~/memorias3` symlink.

## License

**Personal Use License (Non-Commercial)** — free to use and modify for personal,
non-commercial purposes; commercial use is prohibited. See `/opt/memorias3/LICENSE`
(also `LICENSE` in the repository).
