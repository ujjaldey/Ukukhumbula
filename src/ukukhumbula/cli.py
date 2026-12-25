"""Command-line interface: parse arguments, configure logging, run the app."""

from __future__ import annotations

import argparse
from collections.abc import Sequence

from .app import run
from .logging_setup import DEFAULT_LOG_DIR, DEFAULT_LOG_FILE, LOG_RETENTION_DAYS, setup_logging


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        prog="ukukhumbula",
        description="Hello-world boilerplate that runs on the Raspberry Pi over SSH.",
    )
    parser.add_argument("--name", default="World", help="who to greet (default: World)")
    parser.add_argument(
        "--log-file",
        default=None,
        metavar="PATH",
        help="running log file (env: UKK_LOG_FILE, default "
        f"{DEFAULT_LOG_DIR}/{DEFAULT_LOG_FILE}); rotates daily and keeps only "
        f"the last {LOG_RETENTION_DAYS} days",
    )
    return parser.parse_args(argv)


def cli(argv: Sequence[str] | None = None) -> int:
    """Entry point: parse arguments, set up logging and run the app."""
    args = parse_args(argv)
    setup_logging(args.log_file)
    run(args.name)
    return 0
