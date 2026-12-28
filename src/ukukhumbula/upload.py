"""CLI wrapper around the generic `PhotoUploader` service."""

from __future__ import annotations

import argparse
import sys
import time
from collections.abc import Sequence
from typing import TextIO

from .config import CONFIG_ENV_VAR, DEFAULT_CONFIG_FILE, ConfigError, load_config
from .uploader import (
    ImageAdjustments,
    PhotoUploader,
    UploadReport,
    UploadSourceError,
)


class _UploaderTui:
    """Fixed-screen border TUI for the uploader when stdout/stderr are a terminal."""

    BOX_WIDTH = 66

    def __init__(self, stdout: TextIO, stderr: TextIO) -> None:
        self.stdout = stdout
        self.stderr = stderr
        self.start = time.monotonic()
        self.source = ""
        self.display_label = ""
        self.index = 0
        self.total = 0
        self.current_name = ""
        self.status = "Preparing upload"

    @staticmethod
    def _elapsed(start: float) -> str:
        secs = max(0, int(time.monotonic() - start))
        return f"{secs // 3600:02d}:{(secs % 3600) // 60:02d}:{secs % 60:02d}"

    def _border(self) -> str:
        return "+" + "-" * (self.BOX_WIDTH + 2) + "+"

    def _line(self, text: str, style: str = "") -> str:
        padded = text[: self.BOX_WIDTH].ljust(self.BOX_WIDTH)
        return f"| {style}{padded}\x1b[0m |"

    def _draw(self) -> None:
        pct = 0 if self.total <= 0 else min(100, self.index * 100 // self.total)
        filled = pct // 5
        bar = "#" * filled + "-" * (20 - filled)
        progress = (
            f"[{bar}] {pct:3d}%   {self.index}/{self.total} files   "
            f"Elapsed {self._elapsed(self.start)}"
        )
        border = self._border()
        lines = [
            "\x1b[H",
            f"\x1b[34m{border}\x1b[0m",
            self._line("Memorias3 Uploader", "\x1b[1;34m"),
            self._line(f"Source: {self.source}", "\x1b[2m"),
            self._line(f"Display: {self.display_label}", "\x1b[2m"),
            f"\x1b[34m{border}\x1b[0m",
            self._line(progress, "\x1b[1;32m"),
            self._line(self.status, "\x1b[36m"),
            f"\x1b[34m{border}\x1b[0m",
            "\x1b[J",
        ]
        self.stdout.write("\n".join(lines))
        self.stdout.flush()

    def start_screen(self, source: str, display_label: str) -> None:
        self.source = source
        self.display_label = display_label
        self.stdout.write("\x1b[2J\x1b[H")
        self._draw()

    def progress(self, index: int, total: int, name: str) -> None:
        self.index = index
        self.total = total
        self.current_name = name
        self.status = f"Processing {index}/{total}: {name}"
        self._draw()

    def fail(self, reason: str) -> None:
        self.stdout.write("\x1b[2J\x1b[H")
        border = self._border()
        lines = [
            f"\x1b[31m{border}\x1b[0m",
            self._line("Memorias3 Upload failed", "\x1b[1;31m"),
            self._line(f"Reason: {reason}", "\x1b[31m"),
            self._line(f"Elapsed: {self._elapsed(self.start)}", "\x1b[2m"),
            f"\x1b[31m{border}\x1b[0m",
            "",
        ]
        self.stdout.write("\n".join(lines))
        self.stdout.flush()

    def finish(self, report: UploadReport) -> None:
        self.stdout.write("\x1b[2J\x1b[H")
        border = self._border()
        ok = report.success
        color = "\x1b[32m" if ok else "\x1b[31m"
        title = "Memorias3 upload complete" if ok else "Memorias3 upload finished with errors"
        lines = [
            f"{color}{border}\x1b[0m",
            self._line(title, f"\x1b[1;{32 if ok else 31}m"),
            self._line(
                f"Summary: {report.uploaded_count} uploaded · {report.skipped_count} skipped · "
                f"{report.ignored_count} ignored · {report.failed_count} failed",
                color,
            ),
            self._line(f"Elapsed: {self._elapsed(self.start)}   Folder: {self.source}", "\x1b[2m"),
        ]
        for failure in report.failed[:5]:
            lines.append(self._line(f"FAILED: {failure.source}: {failure.error}", "\x1b[31m"))
        if report.failed_count > 5:
            lines.append(self._line(f"... and {report.failed_count - 5} more failures", "\x1b[31m"))
        for skipped in report.skipped[:3]:
            lines.append(self._line(f"Skipped: {skipped.source}: {skipped.reason}", "\x1b[33m"))
        if report.skipped_count > 3:
            lines.append(self._line(f"... and {report.skipped_count - 3} more skipped", "\x1b[33m"))
        lines.extend([f"{color}{border}\x1b[0m", ""])
        self.stdout.write("\n".join(lines))
        self.stdout.flush()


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
        tui = None
        if (
            getattr(self.stdout, "isatty", lambda: False)()
            and getattr(self.stderr, "isatty", lambda: False)()
            and sys.stdin.isatty()
        ):
            tui = _UploaderTui(self.stdout, self.stderr)
        try:
            adjustments = ImageAdjustments(
                brightness=args.brightness,
                contrast=args.contrast,
                sharpness=args.sharpness,
                saturation=args.saturation,
            )
            adjustments.validate()
        except ValueError as exc:
            message = f"invalid image adjustment: {exc}"
            if tui is not None:
                tui.fail(message)
            else:
                print(f"ERROR: {message}", file=self.stderr)
            return 2
        try:
            config = load_config(args.config)
        except ConfigError as exc:
            message = f"invalid configuration: {exc}"
            if tui is not None:
                tui.fail(message)
            else:
                print(f"ERROR: {message}", file=self.stderr)
            return 2
        uploader = PhotoUploader.from_config(
            config,
            adjustments=adjustments,
            overwrite=args.overwrite,
            recursive=args.recursive,
        )
        display_label = (
            f"{config.display.driver.upper()} {config.display.width}x{config.display.height} "
            f"color_mode={config.display.color_mode} -> {uploader.converter.format.value}"
        )
        if tui is not None:
            tui.start_screen(str(args.source), display_label)
        else:
            print(
                f"Display: {config.display.driver} {config.display.width}x"
                f"{config.display.height} color_mode={config.display.color_mode} -> "
                f"format={uploader.converter.format.value}",
                file=self.stdout,
            )
            print(f"Photos folder: {config.slideshow.photos_dir}", file=self.stdout)
        try:
            report = uploader.upload_path(args.source, progress=tui.progress if tui else None)
        except UploadSourceError as exc:
            if tui is not None:
                tui.fail(str(exc))
            else:
                print(f"ERROR: {exc}", file=self.stderr)
            return 1
        if tui is not None:
            tui.finish(report)
        else:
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
