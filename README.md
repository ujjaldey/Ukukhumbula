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
3. Installs the pinned Waveshare e-Paper library (`waveshare_epd`) and `qrcode==8.2`
   into the project-local `.deps/` folder (no sudo pip, no system Python pollution).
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
- The banner is **disabled by default for now** (`show_banner = 0` in the database);
  the slideshow starts directly. You can enable it in the database (see below).
- **No photos yet?** A fresh installation has none. After the banner (if enabled), the
  screen shows **“No photos found” / “Add photos to get started”** for **30 seconds**,
  then the app clears the screen, puts the panel to deep sleep and exits cleanly
  (exit code 0). Add your photos to `photos/` and run the app again.
- Logs go to the terminal and to `logs/ukukhumbula.log` (rotated daily, kept 7 days).
- To stop it: press **Ctrl-C** in the terminal.

You can also start it explicitly with the Pi's Python wrapper:

```bash
./scripts/rpi/python.sh -m ukukhumbula
```

### Add your own photos

- Put photos in `photos/` (the installer creates it empty), then start the app.
  Supported formats: `.jpg`, `.jpeg`, `.png`, `.webp`, `.bmp`, `.gif`, `.tif`, `.tiff`.
- New files are added to the database automatically and removed files are dropped from
  it; existing metadata/settings are preserved.
- Photos are automatically fitted/cropped to your panel resolution and rotated using
  EXIF orientation.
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

# See current settings / photos
sqlite3 data/ukukhumbula.db "SELECT * FROM settings;"
sqlite3 data/ukukhumbula.db "SELECT filename, visible, favorite, display_count FROM photos;"
```

Settings are read by the app each cycle, so changes take effect without re-running
the installer. `interval_minutes` is read on each slideshow cycle.

## Panel care

- The app puts the panel into deep sleep after showing a photo and after exit.
- e-Paper displays are sensitive: avoid leaving the panel in an active refresh state;
  follow the Waveshare manual for your panel (for the 5.65" F: operating temperature
  15–35 °C, refresh at least once every 24 h, recommended refresh interval ≥ 180 s).
- Pressing Ctrl-C stops the app; during development it exits promptly and leaves the
  last photo on the e-ink panel until the next run clears/refreshes it.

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
| No photos message on screen | Add photos to `photos/`; the app shows the message for 30 s, clears the screen and exits — run it again |
| No image / blank panel | Check wiring and SPI; test with `bash scripts/rpi/python.sh -m ukukhumbula --simulate` to verify logs without hardware |
| View logs | `tail -f logs/ukukhumbula.log` on the Pi |

## Project layout (high level)

```text
config.ini          app configuration (display selection, photos dir, DB path)
photos/             your photos (created empty by the installer; not committed)
data/ukukhumbula.db SQLite photo metadata + settings (created on install/run)
logs/               running logs (rotated, 7-day retention)
assets/fonts/       bundled Alkatra font for the banner
src/ukukhumbula/    application code
scripts/rpi/        Pi-side launcher, dependency installer, debug, service scripts
```

## Development

Working on the code from a laptop (Mac) over SSH, tests, linting, debugging and
service tooling are described in [`DEVELOPMENT.md`](DEVELOPMENT.md).

## License

[MIT](LICENSE) © 2026 Ujjal Dey.
