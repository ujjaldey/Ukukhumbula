"""Allow `python -m ukukhumbula` on the Pi (where the project is not pip-installed)."""

import sys

from .cli import cli

if __name__ == "__main__":
    sys.exit(cli())
