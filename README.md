# UKUKHUMBULA

A personal Python e-ink photo frame for the **Raspberry Pi**. It runs **directly on
the Raspberry Pi** with a Waveshare e-Paper display: it shows a short banner (when
enabled), then rotates the photos you upload to `photos/` as a slideshow. If there are
no photos yet, it displays a **“No photos found — Add photos to get started”** screen.

- **End-user setup (this file):** install and run UKUKHUMBULA directly on your
  Raspberry Pi.
- **Development guide:** [`DEVELOPMENT.md`](DEVELOPMENT.md) — coding on a laptop and
  deploying/testing on the Pi over SSH, tests, debugging and internals.
- **Requirements / notes:** [`requirements.md`](requirements.md) ·
  [`AGENTS.md`](AGENTS.md) (contributor/agent guide).

## What you need

- A **Raspberry Pi** (developed on a Raspberry Pi 4 Model B, Debian/Raspberry Pi OS 13
  "trixie", Python 3.13; Python 3.9+ works) with internet access during installation.
- A **Waveshare e-Paper display**. The default development panel is the
  **Waveshare 5.65inch e-Paper Module (F)** — 600×448 px, 7 colours. Any Waveshare
  panel supported by the bundled `waveshare_epd` library can be selected in
  `config.ini` with its driver name and resolution.
- The project folder on the Pi (git clone or copied folder).
- No laptop, SSH deployment or `uv` is required when running directly on the Pi.

## 1. Prepare the Raspberry Pi (once)

1. Use Raspberry Pi OS / Debian with **SPI enabled**:

   ```bash
   sudo raspi-config
   # Interface Options -> SPI -> Yes, then reboot
   ```

   After reboot, confirm `/dev/spidev0.0` exists:

   ```bash
   ls /dev/spidev0.0
   ```

2. Make sure your login user is in the `spi` and `gpio` groups (the installer checks
   this). If not:

   ```bash
   sudo usermod -aG spi,gpio "$USER"
   # log out and back in (or reboot) afterwards
   ```

3. Connect the e-Paper display to the 40-pin header (or with the 8-pin cable). For a
   HAT-style connection the relevant pins are:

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

   Always follow the wiring/voltage table in your panel's Waveshare wiki page.

## 2. Get the project onto the Pi

Copy the project folder to the Pi, for example with `git clone` on the Pi itself
(replace `<repo-url>` with the repository URL you use) or `scp -r` from another
computer:

```bash
git clone <repo-url> Ukukhumbula
cd Ukukhumbula
```

All commands below are run **on the Raspberry Pi**, from the project folder.

## 3. Select your display (`config.ini`)

Edit `config.ini` in the project root:

```ini
[display]
# Waveshare driver module under `waveshare_epd` (e.g. epd5in65f, epd7in5_V2, epd7in5b_V2)
driver = epd5in65f
# Panel resolution in pixels (from the Waveshare wiki / driver)
width = 600
height = 448
# auto | mono | bwr | color | gray4
color_mode = auto

[slideshow]
photos_dir = photos
db_path = data/ukukhumbula.db
```

- The shipped default (`epd5in65f`, 600×448) matches the Waveshare 5.65inch
  e-Paper Module (F). For another Waveshare panel, set its driver module name,
  `width` and `height`. `color_mode = auto` works for colour and mono panels (it also
  detects two-buffer B/W/Red drivers); set `mono`, `bwr` or `gray4` explicitly if
  needed.
- `photos_dir` is where photos live; `db_path` is the SQLite database for photo
  metadata/settings. Both are created automatically during install.

## 4. Install dependencies + empty photo library (once)

Run the installer **directly on the Pi** as your normal login user (it uses `sudo`
for missing apt packages; keep the project folder owned/writable by your user):

```bash
bash scripts/rpi/install-deps.sh
```

This script:

1. Checks/installs the required system Python packages (Pillow, numpy, spidev,
   gpiozero, pip, git) using apt only if something is missing.
2. Checks SPI (`/dev/spidev0.0`) and group membership.
3. Installs the pinned Waveshare e-Paper library (`waveshare_epd`), `qrcode==8.2`
   and the image format decoders (`pillow-heif` for HEIC/HEIF, `rawpy` for
   RAW/DNG) into the project-local `.deps/` folder (no sudo pip, no system Python
   pollution).
4. Verifies the selected driver and panel resolution from `config.ini`.
5. **Initializes an empty photo library:** creates the `photos/` folder (empty — no
   sample photos are installed) and `data/ukukhumbula.db` with the `photos` and
   `settings` tables, zero photo rows and default settings.

Re-running the installer is safe and idempotent. It needs internet access the first
time (to fetch the Waveshare driver and qrcode). If you change `[display]` in
`config.ini` later, run the installer again to verify the new driver; your photos and
DB settings are preserved.

> Note: `make install-deps` is the developer convenience that copies the project from
> a Mac over SSH first; on the Pi directly use `bash scripts/rpi/install-deps.sh`.

## 5. Run the app

From the project folder on the Pi:

```bash
bash scripts/rpi/run.sh
```

- The app starts the slideshow from `photos/` and keeps running until stopped with
  **Ctrl-C** (`SIGINT`) or `SIGTERM`.
- **Sleep window:** by default sleep mode is enabled **01:00–07:00 local time**
  (`sleep_enabled = 1`, `sleep_start = 01:00`, `sleep_end = 07:00` in DB settings).
  When sleep mode starts, the app clears the screen and shows only the regular-weight
  **“Sleeping...”** text (~16 px on 600×448) at a **new random position that keeps
  the whole text on-screen and readable** (it never moves during the same sleep
  period; it is shown once and stays until sleep mode ends). Each time sleep mode is
  (re-)enabled, a new random position is picked. When the window ends the first
  slideshow update resets/initializes the display and clears/refreshes it before
  showing the next photo (or no-photos message).
  If the app starts inside the sleep window, the startup banner is skipped too.
  Windows crossing midnight (e.g. `23:00`–`07:00`) work; set `sleep_enabled = 0` to
  disable.
- The banner is **disabled by default for now** (`show_banner = 0` in the database);
  the slideshow starts directly. You can enable it in the database (see below).
- **No photos yet?** A fresh installation has none. After the banner (if enabled), the
  screen shows **“No photos found” / “Add photos to get started”** for **30 seconds**,
  then the app clears the screen, puts the panel to deep sleep and exits cleanly
  (exit code 0). Add your photos to `photos/` and run the app again.
- Logs go to the terminal and to `logs/ukukhumbula.log` (rotated daily, kept 7 days).
- To stop it: press **Ctrl-C** in the terminal.

Optional run modes (these skip the banner):

```bash
# Force sleep mode immediately: show the "Sleeping..." screen once until stopped
bash scripts/rpi/run.sh --sleep-mode          # alias: --sleep

# Show ONLY one photo forever (no slideshow): by DB photo id or filename in photos/
bash scripts/rpi/run.sh --photo 3
bash scripts/rpi/run.sh --photo sample.png
```

`--sleep-mode` and `--photo` are mutually exclusive. The single-photo mode ignores
the daily sleep schedule/slideshow interval (it keeps that photo on the panel until
stopped).

**Only one instance can run at a time.** The app takes an exclusive lock next to the
DB (`data/ukukhumbula.lock` for the default `data/ukukhumbula.db`). Starting another
instance while one is running logs `another instance is already running (pid ...)`
and exits immediately with code **3** — it does not touch the display or photos.

You can also start it explicitly with the Pi's Python wrapper:

```bash
./scripts/rpi/python.sh -m ukukhumbula [--sleep-mode | --photo ID_OR_FILENAME]
```

### Upload photos with the tool (recommended)

Use the upload tool on the Pi, pointing it at a folder (or a single file). It reads
the supported image files, resizes/crops them to your display resolution, applies
optional enhancements, converts them to the correct format/palette for your display
type, saves PNGs into `photos/` and inserts their metadata rows in
`data/ukukhumbula.db`:

```bash
bash scripts/rpi/upload-photos.sh /path/to/your/photos
```

Optional adjustments (default `1.0` = unchanged; decimals allowed, must be >= 0):

```bash
bash scripts/rpi/upload-photos.sh /path/to/your/photos \
  --brightness 1.1 --contrast 1.15 --sharpness 1.2 --saturation 1.25
```

Other options:

| Option | Meaning |
| --- | --- |
| `--recursive` | Also scan subfolders of the source directory |
| `--overwrite` | Overwrite an existing `photos/<name>.png` instead of creating `<name>_2.png` |
| `--config PATH` | Use a different config file (default `config.ini`) |

Supported input formats: `jpg`/`jpeg`/`jpe`, `png`, `webp`, `bmp`, `gif`,
`tif`/`tiff`, `ppm`/`pgm`/`pbm`/`pnm`, `tga`, `pcx`, `ico`, `dds`, `jp2`,
`heic`/`heif`/`hif`/`avif` (`pillow-heif`), and camera RAW files including
`dng`, `cr2`/`cr3`, `nef`, `arw`, `orf`, `rw2`, `raf`, `pef`, `srw` (`rawpy`).
HEIC/RAW decoders are installed by `bash scripts/rpi/install-deps.sh`; if you run the
tool elsewhere, install them with `uv sync --extra formats` or `pip install
pillow-heif rawpy`.

Each uploaded photo is printed/logged with its new DB `id`, e.g.:

```text
--> id=3 /home/pi/pictures/IMG_1234.HEIC -> IMG_1234.png (new)
```

The converted files are display-ready (panel size + `mono`/`bwr`/`gray4`/7-colour
format from `config.ini [display]`), saved as **lossless PNG** for the best image
quality, so the slideshow shows them as-is.
**Portrait/vertical photos (height > width) are skipped with a message** and nothing
is saved/inserted for them. Photos with a different resolution/aspect ratio are
**center-cropped** to fill the panel size (no stretching). If a target filename
already exists, the tool adds `_2`, `_3`, ... unless `--overwrite` is given. Run the
app (`bash scripts/rpi/run.sh`) afterwards; the DB rows are already inserted.

### Add your own photos manually

- You can also copy already display-ready images into `photos/` (the installer
  creates it empty), then start the app. New files are added to the database
  automatically and removed files are dropped from it; existing metadata/settings are
  preserved.
- Photos are fitted/cropped to your panel resolution and rotated using EXIF
  orientation at display time.
- No sample photos are bundled/committed. For best results on colour e-ink panels use
  bold, saturated images (the panel only renders a limited palette, so subtle
  gradients/photos with many pastel colours look dithered).

### Change settings (interval, banner)

Runtime settings live in the SQLite database (`data/ukukhumbula.db`), not in
`config.ini`. Use `sqlite3` on the Pi (install `sudo apt install sqlite3` if it is
not available), or any SQLite tool:

```bash
# How many minutes each photo stays on screen (default: 1; must be > 0)
sqlite3 data/ukukhumbula.db "UPDATE settings SET value='5' WHERE key='interval_minutes';"

# Show the startup banner (1) or not (0; default seeded as 0 for now)
sqlite3 data/ukukhumbula.db "UPDATE settings SET value='1' WHERE key='show_banner';"

# How long the banner stays on screen in seconds (default: 10; must be > 0)
sqlite3 data/ukukhumbula.db "UPDATE settings SET value='10' WHERE key='banner_seconds';"

# Daily sleep window (local time, HH:MM 24h; default enabled 01:00-07:00)
sqlite3 data/ukukhumbula.db "UPDATE settings SET value='1' WHERE key='sleep_enabled';"
sqlite3 data/ukukhumbula.db "UPDATE settings SET value='01:00' WHERE key='sleep_start';"
sqlite3 data/ukukhumbula.db "UPDATE settings SET value='07:00' WHERE key='sleep_end';"

# Max length of the in-memory FIFO loaded-photo history (default 10; 0 disables)
sqlite3 data/ukukhumbula.db "UPDATE settings SET value='10' WHERE key='photo_history_limit';"

# See current settings / photos
sqlite3 data/ukukhumbula.db "SELECT * FROM settings;"
sqlite3 data/ukukhumbula.db "SELECT filename, visible, favorite, display_count FROM photos;"
```

Settings are read by the app each cycle, so changes take effect without re-running
the installer. `interval_minutes` and the sleep window are read on each slideshow
cycle; sleep times use the Pi's local time (`HH:MM` 24-hour format, start inclusive,
end exclusive).

## Panel care

- The app puts the panel into deep sleep after showing a photo and after exit.
- e-Paper displays are sensitive: avoid leaving the panel in an active refresh state;
  follow the Waveshare manual for your panel (for the 5.65" F: operating temperature
  15–35 °C, refresh at least once every 24 h, recommended refresh interval ≥ 180 s).
- Pressing Ctrl-C stops the app; during development it exits promptly and leaves the
  last photo on the e-ink panel until the next run clears/refreshes it.
- **Note on sleep screen refresh:** the 5.65" F driver/panel does **not support
  partial refresh** (its driver has only full `Clear`/`display`; no partial refresh
  API), so the sleep text is drawn with a full clear + full refresh. It is drawn only
  **once per sleep period** (no periodic refresh while sleeping), which keeps panel
  wear/ghosting low.

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| `/dev/spidev0.0 not found` | Enable SPI in `sudo raspi-config` → Interface Options → SPI → Yes, reboot |
| Warning about `spi`/`gpio` groups | `sudo usermod -aG spi,gpio "$USER"`, then log out/in or reboot |
| `ERROR: invalid or missing config.ini` | Check `config.ini` `[display]` driver/width/height and run again |
| Driver/resolution mismatch error | Set `width`/`height` in `config.ini` to the panel's resolution from the Waveshare wiki, then re-run `bash scripts/rpi/install-deps.sh` |
| Installer asks for a password | apt needs sudo only if packages are missing; enter your Pi user's password |
| `ModuleNotFoundError: No module named 'ukukhumbula'` | Run via `bash scripts/rpi/run.sh` (or `./scripts/rpi/python.sh -m ukukhumbula`) from the project folder |
| `No module named waveshare_epd` / missing Pillow/qrcode | Run `bash scripts/rpi/install-deps.sh` (needs internet) |
| HEIC/RAW upload fails (`pillow-heif` / `rawpy` missing) | Re-run `bash scripts/rpi/install-deps.sh` (installs decoders into `.deps`), or install extras with `uv sync --extra formats` in development |
| Upload tool skipped a file | Only image formats are imported; check the extension and the `FAILED`/`skipped` lines printed by the tool |
| No photos message on screen | Add photos to `photos/` with the upload tool (or copy images); the app shows the message for 30 s, clears the screen and exits — run it again |
| No image / blank panel | Check wiring and SPI; test with `bash scripts/rpi/python.sh -m ukukhumbula --simulate` to verify logs without hardware |
| View logs | `tail -f logs/ukukhumbula.log` on the Pi |

## Project layout (high level)

```text
config.ini          app configuration (display selection, photos dir, DB path)
photos/             your photos (created empty by the installer; not committed)
data/ukukhumbula.db SQLite photo metadata + settings (created on install/run)
logs/               running logs (rotated, 7-day retention)
assets/fonts/       bundled Alkatra font for the banner
src/ukukhumbula/    application code (photo uploader: `uploader.py` + CLI `upload.py`; sleep screen: `sleep_screen.py`)
scripts/rpi/        Pi-side launcher, photo upload tool (`upload-photos.sh`), dependency installer, debug, service scripts
```

## Development

Working on the code from a laptop (Mac) over SSH, tests, linting, debugging and
service tooling are described in [`DEVELOPMENT.md`](DEVELOPMENT.md).

## License

[MIT](LICENSE) © 2026 Ujjal Dey.
