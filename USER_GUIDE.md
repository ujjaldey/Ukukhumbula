# Memorias3 (Ukukhumbula) — User Guide

Memorias3 turns a Raspberry Pi and a Waveshare e-Paper display into a photo frame.
It shows your photos as a slideshow, with a built-in web page for controls, uploads
and settings.

## What you need

- Raspberry Pi with Raspberry Pi OS / Debian, SPI enabled, and internet access during
  installation.
- Waveshare e-Paper display connected to the Raspberry Pi.
- The `memorias3-<version>-rpi.zip` package from the GitHub Actions release build
  (download it from the workflow run's artifacts).

Enable SPI and add your user to the SPI/GPIO groups first:

```bash
sudo raspi-config   # Interface Options -> SPI -> Yes, then reboot
sudo usermod -aG spi,gpio "$USER"   # then log out/in or reboot
```

## Install

Extract the package and run the installer:

```bash
unzip memorias3-<version>-rpi.zip -d memorias3
cd memorias3
bash install.sh
```

The installer asks you to select your **Waveshare display type** (default
`epd5in65f` 600×448; common panels are listed, or choose Custom to enter a driver
name and resolution). It then:

1. Installs required system packages (Python venv, Pillow, numpy, spidev, gpiozero,
   git).
2. Installs the memorias3 wheel, the Waveshare e-Paper driver and optional HEIC/RAW
   decoders.
3. Creates `/opt/memorias3` with `config.ini`, an empty `photos/` folder and the
   SQLite database.
4. Installs the **`memorias3`** systemd service, enables auto-start on boot, and starts
   it.
5. Installs the `memorias3` command for managing the service.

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
  **`http://<hostname>.local:8080/`** (for example `http://raspberrypi.local:8080/`).
  The QR code on the startup banner opens this same URL.
- **Status:** current photo, slideshow controls (Previous, Pause/Resume, Next,
  Sleep now, Wake up now) and photo history (click any history thumbnail to show
  that photo again).
- **Upload Photos:** drag/drop or choose photos, adjust brightness/contrast/
  sharpness/saturation, choose overwrite behavior, and upload. Supported formats
  include JPG, PNG, WEBP, HEIC/HEIF and RAW/DNG. Vertical photos are skipped with a
  message.
- **List Photos:** search/paginate photos, open a photo for details, mark favorites,
  hide/unhide photos, or click **Show now**.
- **Settings:** configure the startup banner, sleep schedule, slide interval and
  photo history limit.

## Files and configuration

| Path | Purpose |
| --- | --- |
| `/opt/memorias3/config.ini` | App config: display driver/size/color mode, photo folder, database path, web host/port/hostname, heartbeat LED |
| `/opt/memorias3/photos/` | Uploaded/display-ready photos |
| `/opt/memorias3/data/ukukhumbula.db` | Photo metadata and user settings |
| `/opt/memorias3/logs/` | Rotating application logs |

To change display, web or heartbeat settings, edit `/opt/memorias3/config.ini`, then:

```bash
memorias3 restart
```

## Troubleshooting

- **`/dev/spidev0.0` not found:** enable SPI with `sudo raspi-config` and reboot.
- **No photos / "No photos found":** upload photos through the web UI or copy
  display-ready PNGs into `/opt/memorias3/photos/`.
- **Web UI not reachable by hostname:** ensure mDNS/Avahi is working or use the Pi's
  IP address; check `hostname` in `/opt/memorias3/config.ini`.
- **See errors:** `memorias3 logs` or `/opt/memorias3/logs/ukukhumbula.log`.

## Uninstall

```bash
sudo systemctl disable --now memorias3
sudo rm -f /etc/systemd/system/memorias3.service /usr/local/bin/memorias3
sudo rm -rf /opt/memorias3
sudo systemctl daemon-reload
```
