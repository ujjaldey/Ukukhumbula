"""CLI wrapper around the generic `PhotoUploader` service."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from typing import TextIO

from .config import CONFIG_ENV_VAR, DEFAULT_CONFIG_FILE, ConfigError, load_config
from .uploader import (
    ImageAdjustments,
    PhotoUploader,
    UploadReport,
    UploadSourceError,
)


class UploadCommand:
    """Run the photo upload/convert CLI (thin UI layer over `PhotoUploader`)."""

    def __init__(
        self,
        argv: Sequence[str] | None = None,
        *,
        stdout: TextIO | None = None,
        stderr: TextIO | None = None,
    ) -> None:
        self.argv = argv
        self.stdout = stdout if stdout is not None else sys.stdout
        self.stderr = stderr if stderr is not None else sys.stderr

    def build_parser(self) -> argparse.ArgumentParser:
        parser = argparse.ArgumentParser(
            prog="python -m ukukhumbula.upload",
            description="Upload/convert photos for the configured e-Paper display: "
            "resizes/crops to the panel, applies optional enhancements, converts to the "
            "display palette and writes PNGs into the slideshow photos folder with DB "
            "metadata rows.",
        )
        parser.add_argument("source", help="source photo file or directory")
        parser.add_argument(
            "--config",
            default=None,
            metavar="PATH",
            help=f"application config file (env: {CONFIG_ENV_VAR}, default {DEFAULT_CONFIG_FILE})",
        )
        parser.add_argument(
            "--brightness",
            type=float,
            default=1.0,
            metavar="FACTOR",
            help="brightness factor (1.0 = unchanged, >1 brighter, 0 = black; default 1.0)",
        )
        parser.add_argument(
            "--contrast",
            type=float,
            default=1.0,
            metavar="FACTOR",
            help="contrast factor (1.0 = unchanged, >1 more contrast; default 1.0)",
        )
        parser.add_argument(
            "--sharpness",
            type=float,
            default=1.0,
            metavar="FACTOR",
            help="sharpness factor (1.0 = unchanged, >1 sharper; default 1.0)",
        )
        parser.add_argument(
            "--saturation",
            type=float,
            default=1.0,
            metavar="FACTOR",
            help="saturation/colour factor (1.0 = unchanged, 0 = grayscale; default 1.0)",
        )
        parser.add_argument(
            "--recursive",
            action="store_true",
            help="include subdirectories when SOURCE is a directory",
        )
        parser.add_argument(
            "--overwrite",
            action="store_true",
            help="overwrite an existing converted file with the same name "
            "(default: add _2, _3, ... suffix)",
        )
        return parser

    def run(self) -> int:
        args = self.build_parser().parse_args(self.argv)
        try:
            adjustments = ImageAdjustments(
                brightness=args.brightness,
                contrast=args.contrast,
                sharpness=args.sharpness,
                saturation=args.saturation,
            )
            adjustments.validate()
        except ValueError as exc:
            print(f"ERROR: invalid image adjustment: {exc}", file=self.stderr)
            return 2
        try:
            config = load_config(args.config)
        except ConfigError as exc:
            print(f"ERROR: invalid configuration: {exc}", file=self.stderr)
            return 2
        uploader = PhotoUploader.from_config(
            config,
            adjustments=adjustments,
            overwrite=args.overwrite,
            recursive=args.recursive,
        )
        print(
            f"Display: {config.display.driver} {config.display.width}x"
            f"{config.display.height} color_mode={config.display.color_mode} -> "
            f"format={uploader.converter.format.value}",
            file=self.stdout,
        )
        print(f"Photos folder: {config.slideshow.photos_dir}", file=self.stdout)
        try:
            report = uploader.upload_path(args.source)
        except UploadSourceError as exc:
            print(f"ERROR: {exc}", file=self.stderr)
            return 1
        self._print_report(report)
        return 0 if report.success else 1

    def _print_report(self, report: UploadReport) -> None:
        for photo in report.uploaded:
            action = "new" if photo.row_inserted else "updated"
            print(
                f"--> id={photo.photo_id} {photo.source} -> {photo.filename} ({action})",
                file=self.stdout,
            )
        for skipped in report.skipped:
            print(f"--> skipped: {skipped.source}: {skipped.reason}", file=self.stdout)
        for item in report.ignored:
            print(f"--> skipped (not a supported image): {item}", file=self.stdout)
        for failure in report.failed:
            print(f"--> FAILED {failure.source}: {failure.error}", file=self.stderr)
        print(
            f"Summary: {report.uploaded_count} uploaded, {report.skipped_count} skipped, "
            f"{report.ignored_count} ignored, {report.failed_count} failed",
            file=self.stdout,
        )


def main(argv: Sequence[str] | None = None) -> int:
    """Module entry point: ``python -m ukukhumbula.upload ...``."""
    return UploadCommand(argv).run()


if __name__ == "__main__":
    raise SystemExit(main())
