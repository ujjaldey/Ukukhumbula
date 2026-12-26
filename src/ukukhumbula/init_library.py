"""Initialize the photo library for the configured display (run by ``install-deps``).

A fresh installation has **no photos**: this creates ``photos/`` empty, creates the
SQLite database/tables and inserts default settings (no photo rows, no sample images).
Re-running is safe: existing photos, metadata and settings are preserved.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from .config import CONFIG_ENV_VAR, DEFAULT_CONFIG_FILE, ConfigError, load_config
from .photo_library import ensure_library, list_photos


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point: create the empty photo library/DB with default settings."""
    parser = argparse.ArgumentParser(
        prog="python -m ukukhumbula.init_library",
        description="Initialize the empty photos folder and SQLite photo library for "
        "the display selected in config.ini.",
    )
    parser.add_argument(
        "--config",
        default=None,
        metavar="PATH",
        help=f"application config file (env: {CONFIG_ENV_VAR}, default {DEFAULT_CONFIG_FILE})",
    )
    args = parser.parse_args(argv)
    try:
        config = load_config(args.config)
    except ConfigError as exc:
        print(f"ERROR: invalid configuration: {exc}", file=sys.stderr)
        return 2
    connection = ensure_library(config.slideshow.db_path, config.slideshow.photos_dir)
    try:
        count = len(list_photos(connection))
    finally:
        connection.close()
    print(
        f"--> photo library ready: {count} photo(s) in {config.slideshow.db_path} "
        f"(photos_dir={config.slideshow.photos_dir}, "
        f"display={config.display.width}x{config.display.height}, "
        f"color_mode={config.display.color_mode})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
