"""Hello-world entry point: greet the world and say where the code really ran."""

from __future__ import annotations

import argparse
import logging
import platform
import sys
from collections.abc import Sequence

from .logging_setup import setup_logging

log = logging.getLogger("ukukhumbula")


def greet(name: str = "World") -> str:
    return f"Hello, {name}!"


def runtime_info() -> str:
    return (
        f"from host={platform.node()} machine={platform.machine()} "
        f"python={sys.version.split()[0]} executable={sys.executable}"
    )


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="ukukhumbula",
        description="Hello-world boilerplate that runs on the Raspberry Pi over SSH.",
    )
    parser.add_argument("--name", default="World", help="who to greet (default: World)")
    parser.add_argument(
        "--log-file",
        default=None,
        metavar="PATH",
        help="running log file (env: UKK_LOG_FILE, default logs/ukukhumbula.log); "
        "rotates daily and keeps only the last 7 days",
    )
    return parser.parse_args(argv)


def cli(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    setup_logging(args.log_file)
    log.info("%s", greet(args.name))
    log.info("%s", runtime_info())
    return 0


def main() -> None:
    sys.exit(cli())


if __name__ == "__main__":
    main()
