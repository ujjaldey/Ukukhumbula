"""ukukhumbula: Raspberry Pi e-Paper photo frame application."""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as _package_version

__version__ = "0.1.0"


def app_version() -> str:
    """Installed application version from wheel metadata, falling back to __version__."""
    try:
        return _package_version("ukukhumbula")
    except PackageNotFoundError:
        return __version__
