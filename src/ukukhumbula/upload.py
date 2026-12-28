"""CLI wrapper around the generic `PhotoUploader` service."""

from __future__ import annotations

import argparse
import contextlib
import math
import signal
import sys
import threading
import time
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from typing import TextIO

from .config import (
    CONFIG_ENV_VAR,
    DEFAULT_CONFIG_FILE,
    Config,
    ConfigError,
    SlideshowConfig,
    config_path,
    load_config,
)
from .epaper import (
    DEFAULT_BRIGHTNESS,
    DEFAULT_CONTRAST,
    DEFAULT_SATURATION,
    DEFAULT_SHARPNESS,
)
from .photos import scan_photos
from .uploader import (
    DisplayImageConverter,
    ImageAdjustments,
    PhotoUploader,
    UploadReport,
    UploadSourceError,
)


class _UploaderTui:
    """Fixed-screen border TUI for the uploader when stdout/stderr are a terminal."""

    BOX_WIDTH = 116

    def __init__(self, stdout: TextIO, stderr: TextIO) -> None:
        self.stdout = stdout
        self.stderr = stderr
        self.start = time.monotonic()
        self.source = ""
        self.output_dir = ""
        self.display_label = ""
        self.mode_label = "append"
        self.recursive_label = "no"
        self.adjustments_label = (
            f"Brightness {DEFAULT_BRIGHTNESS:.2f}  Contrast {DEFAULT_CONTRAST:.2f}  "
            f"Sharpness {DEFAULT_SHARPNESS:.2f}  Saturation {DEFAULT_SATURATION:.2f}"
        )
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
            self._line(f"Output: {self.output_dir}", "\x1b[2m"),
            self._line(f"Display: {self.display_label}", "\x1b[2m"),
            self._line(
                f"Mode: {self.mode_label}   Recursive: {self.recursive_label}",
                "\x1b[2m",
            ),
            self._line(self.adjustments_label, "\x1b[2m"),
            f"\x1b[34m{border}\x1b[0m",
            self._line(progress, "\x1b[1;32m"),
            self._line(self.status, "\x1b[36m"),
            f"\x1b[34m{border}\x1b[0m",
            "\x1b[J",
        ]
        self.stdout.write("\n".join(lines))
        self.stdout.flush()

    def setup_screen(self, output_dir: str, display_label: str) -> None:
        border = self._border()
        lines = [
            "\x1b[2J\x1b[H",
            f"\x1b[34m{border}\x1b[0m",
            self._line("Memorias3 Uploader - Setup", "\x1b[1;34m"),
            self._line(f"Output: {output_dir}", "\x1b[2m"),
            self._line(f"Display: {display_label}", "\x1b[2m"),
            f"\x1b[34m{border}\x1b[0m",
            "",
        ]
        self.stdout.write("\n".join(lines) + "\n")
        self.stdout.flush()

    def start_screen(
        self,
        source: str,
        display_label: str,
        output_dir: str,
        mode_label: str,
        recursive: bool,
        adjustments: ImageAdjustments,
    ) -> None:
        self.source = source
        self.output_dir = output_dir
        self.display_label = display_label
        self.mode_label = mode_label
        self.recursive_label = "yes" if recursive else "no"
        self.adjustments_label = (
            f"Brightness {adjustments.brightness:.2f}  Contrast {adjustments.contrast:.2f}  "
            f"Sharpness {adjustments.sharpness:.2f}  Saturation {adjustments.saturation:.2f}"
        )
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
        if report.cancelled:
            color = "\x1b[33m"
            title = "Memorias3 upload interrupted"
            title_style = "\x1b[1;33m"
        else:
            color = "\x1b[32m" if ok else "\x1b[31m"
            title = "Memorias3 upload complete" if ok else "Memorias3 upload finished with errors"
            title_style = f"\x1b[1;{32 if ok else 31}m"
        lines = [
            f"{color}{border}\x1b[0m",
            self._line(title, title_style),
            self._line(
                f"Summary: {report.uploaded_count} uploaded · {report.skipped_count} skipped · "
                f"{report.ignored_count} ignored · {report.failed_count} failed",
                color,
            ),
            self._line(f"Source: {self.source}", "\x1b[2m"),
            self._line(f"Output: {self.output_dir}", "\x1b[2m"),
            self._line(
                f"Mode: {self.mode_label}   Recursive: {self.recursive_label}   "
                f"Elapsed: {self._elapsed(self.start)}",
                "\x1b[2m",
            ),
            self._line(self.adjustments_label, "\x1b[2m"),
        ]
        if report.cancelled:
            lines.append(self._line("Stopped by user; completed files were kept.", "\x1b[33m"))
        for skipped in report.skipped[:3]:
            lines.append(self._line(f"Skipped: {skipped.source}: {skipped.reason}", "\x1b[33m"))
        if report.skipped_count > 3:
            lines.append(self._line(f"... and {report.skipped_count - 3} more skipped", "\x1b[33m"))
        lines.extend([f"{color}{border}\x1b[0m"])
        if report.failed:
            lines.append("")
            lines.append(f"\x1b[1;31mFailed files ({report.failed_count}):\x1b[0m")
            for failure in report.failed:
                lines.append(f"  {failure.source}")
                lines.append(f"    \x1b[31m{failure.error}\x1b[0m")
        lines.append("")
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
        stdin: TextIO | None = None,
    ) -> None:
        self.argv = argv
        self.stdout = stdout if stdout is not None else sys.stdout
        self.stderr = stderr if stderr is not None else sys.stderr
        self.stdin = stdin if stdin is not None else sys.stdin

    def build_parser(self) -> argparse.ArgumentParser:
        parser = argparse.ArgumentParser(
            prog="python -m ukukhumbula.upload",
            description="Upload/convert photos for the configured e-Paper display: "
            "center-crops/resizes to the panel, applies optional enhancements, writes "
            "full-colour JPEG photos into the slideshow folder with DB metadata rows. "
            "Run with no path in a terminal for interactive prompts (input, recursion, "
            "append/overwrite/fresh mode, adjustments).",
        )
        parser.add_argument(
            "source",
            nargs="?",
            default=None,
            help="source photo file or directory (omit in a terminal for interactive prompts)",
        )
        parser.add_argument(
            "--config",
            default=None,
            metavar="PATH",
            help=f"application config file (env: {CONFIG_ENV_VAR}, default {DEFAULT_CONFIG_FILE})",
        )
        parser.add_argument(
            "--brightness",
            type=float,
            default=DEFAULT_BRIGHTNESS,
            metavar="FACTOR",
            help=(
                "brightness factor (1.0 = unchanged, 1.1 = brighter, 0.9 = darker, 0 = black; "
                f"default {DEFAULT_BRIGHTNESS:.2f})"
            ),
        )
        parser.add_argument(
            "--contrast",
            type=float,
            default=DEFAULT_CONTRAST,
            metavar="FACTOR",
            help=(
                "contrast factor (1.0 = unchanged, 1.1 = stronger, 0.9 = softer; "
                f"default {DEFAULT_CONTRAST:.2f})"
            ),
        )
        parser.add_argument(
            "--sharpness",
            type=float,
            default=DEFAULT_SHARPNESS,
            metavar="FACTOR",
            help=(
                "sharpness factor (1.0 = unchanged, 1.1 = sharper, 0.9 = softer; "
                f"default {DEFAULT_SHARPNESS:.2f})"
            ),
        )
        parser.add_argument(
            "--saturation",
            type=float,
            default=DEFAULT_SATURATION,
            metavar="FACTOR",
            help=(
                "saturation/colour factor (1.0 = unchanged, 1.1 = stronger, 0.9 = weaker, "
                f"0 = grayscale; default {DEFAULT_SATURATION:.2f})"
            ),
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
        parser.add_argument(
            "--fresh",
            action="store_true",
            help="delete all existing photos and DB photo rows before uploading (fresh start)",
        )
        return parser

    def _is_tty(self) -> bool:
        return bool(
            getattr(self.stdout, "isatty", lambda: False)()
            and getattr(self.stderr, "isatty", lambda: False)()
            and getattr(self.stdin, "isatty", lambda: False)()
        )

    @staticmethod
    def _mode_label(overwrite: bool, fresh: bool) -> str:
        if fresh:
            return "fresh start"
        if overwrite:
            return "overwrite"
        return "append"

    def _ask(self, label: str, default: str | None = None) -> str:
        suffix = f" [{default}]" if default is not None else ""
        self.stdout.write(f"  ? {label}{suffix}: ")
        self.stdout.flush()
        line = self.stdin.readline()
        if line == "":
            raise EOFError
        value = line.strip()
        if value == "" and default is not None:
            return default
        return value

    def _ask_yes_no(self, label: str, default: bool) -> bool:
        while True:
            raw = self._ask(f"{label} (y/n)", "y" if default else "n").lower()
            if raw in ("y", "yes"):
                return True
            if raw in ("n", "no"):
                return False
            self.stdout.write("  ! Please answer y or n\n")

    def _ask_float(self, label: str, default: float) -> float:
        while True:
            raw = self._ask(label, f"{default:.2f}")
            try:
                value = float(raw)
            except ValueError:
                self.stdout.write("  ! Please enter a number >= 0\n")
                continue
            if not math.isfinite(value) or value < 0:
                self.stdout.write("  ! Please enter a finite number >= 0\n")
                continue
            return value

    def _run_wizard(
        self, args: argparse.Namespace, config: Config, display_label: str, tui: _UploaderTui
    ) -> bool:
        photos_dir = str(config.slideshow.photos_dir)
        tui.setup_screen(photos_dir, display_label)
        while True:
            raw = self._ask("Input photo file or folder")
            if not raw:
                self.stdout.write("  ! Input path is required\n")
                continue
            source_path = Path(raw).expanduser()
            if not source_path.exists():
                self.stdout.write(f"  ! Path not found: {source_path}\n")
                continue
            if not (source_path.is_file() or source_path.is_dir()):
                self.stdout.write(f"  ! Not a file or folder: {source_path}\n")
                continue
            source = str(source_path.resolve())
            break

        recursive = False
        if source_path.is_dir():
            recursive = self._ask_yes_no("Include subfolders recursively?", bool(args.recursive))

        self.stdout.write("  Upload mode:\n")
        self.stdout.write(
            "    1) Append    - keep existing photos, add new (uses _2, _3 on collisions)\n"
        )
        self.stdout.write("    2) Overwrite - replace existing photo with the same filename\n")
        self.stdout.write(
            "    3) Fresh     - delete all existing photos and database entries, then upload\n"
        )
        if args.fresh:
            default_mode = "3"
        elif args.overwrite:
            default_mode = "2"
        else:
            default_mode = "1"
        mode = ""
        while not mode:
            raw = self._ask("Choose mode (1/2/3)", default_mode).lower()
            if raw in ("1", "append", "a"):
                mode = "append"
            elif raw in ("2", "overwrite", "o"):
                mode = "overwrite"
            elif raw in ("3", "fresh", "f", "clean", "cleanup"):
                mode = "fresh"
            else:
                self.stdout.write("  ! Please choose 1, 2 or 3\n")

        overwrite = mode == "overwrite"
        fresh = mode == "fresh"
        if fresh:
            existing_count = len(scan_photos(photos_dir))
            confirm = self._ask_yes_no(
                f"Delete ALL {existing_count} existing photo(s) and database entries in "
                f"{photos_dir}?",
                False,
            )
            if not confirm:
                self.stdout.write("  Upload cancelled.\n")
                return False

        args.source = source
        args.recursive = recursive
        args.overwrite = overwrite
        args.fresh = fresh
        args.brightness = self._ask_float("Brightness (1.0 = unchanged)", args.brightness)
        args.contrast = self._ask_float("Contrast (1.0 = unchanged)", args.contrast)
        args.sharpness = self._ask_float("Sharpness (1.0 = unchanged)", args.sharpness)
        args.saturation = self._ask_float(
            "Saturation (1.0 = unchanged, 0 = grayscale)", args.saturation
        )
        return True

    def run(self) -> int:
        args = self.build_parser().parse_args(self.argv)
        tui = _UploaderTui(self.stdout, self.stderr) if self._is_tty() else None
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
        config_file = config_path(args.config)
        try:
            config = load_config(config_file)
        except ConfigError as exc:
            message = f"invalid configuration: {exc}"
            if tui is not None:
                tui.fail(message)
            else:
                print(f"ERROR: {message}", file=self.stderr)
            return 2
        config_dir = config_file.expanduser().resolve().parent

        def resolve_config_path(value: str) -> str:
            path = Path(value).expanduser()
            return str(path if path.is_absolute() else config_dir / path)

        config = replace(
            config,
            slideshow=SlideshowConfig(
                photos_dir=resolve_config_path(config.slideshow.photos_dir),
                db_path=resolve_config_path(config.slideshow.db_path),
            ),
        )
        display_label = (
            f"{config.display.driver.upper()} {config.display.width}x{config.display.height} "
            f"color_mode={config.display.color_mode} -> "
            f"{DisplayImageConverter(config.display).format.value}"
        )
        if tui is not None and args.source is None:
            try:
                proceed = self._run_wizard(args, config, display_label, tui)
            except (EOFError, KeyboardInterrupt):
                self.stdout.write("\n  Upload cancelled.\n")
                return 0
            if not proceed:
                return 0
        if args.source is None:
            message = "source path is required when not running in an interactive terminal"
            if tui is not None:
                tui.fail(message)
            else:
                print(f"ERROR: {message}", file=self.stderr)
            return 2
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
        stop_event = threading.Event()
        uploader = PhotoUploader.from_config(
            config,
            adjustments=adjustments,
            overwrite=args.overwrite,
            recursive=args.recursive,
            isolate_files=True,
            fresh=args.fresh,
            stop_event=stop_event,
        )
        mode_label = self._mode_label(args.overwrite, args.fresh)
        if tui is not None:
            tui.start_screen(
                str(args.source),
                display_label,
                str(config.slideshow.photos_dir),
                mode_label,
                bool(args.recursive),
                adjustments,
            )
        else:
            print(
                f"Display: {config.display.driver} {config.display.width}x"
                f"{config.display.height} color_mode={config.display.color_mode} -> "
                f"format={uploader.converter.format.value}",
                file=self.stdout,
            )
            print(f"Photos folder: {config.slideshow.photos_dir}", file=self.stdout)
            print(f"Mode: {mode_label}", file=self.stdout)
            print(f"Recursive: {'yes' if args.recursive else 'no'}", file=self.stdout)
            print(
                f"Adjustments: brightness={adjustments.brightness:.2f} "
                f"contrast={adjustments.contrast:.2f} sharpness={adjustments.sharpness:.2f} "
                f"saturation={adjustments.saturation:.2f}",
                file=self.stdout,
            )
        previous_handlers: dict[int, object] = {}

        def handle_signal(signum: int, _frame: object) -> None:
            stop_event.set()

        for sig in (signal.SIGINT, signal.SIGTERM):
            with contextlib.suppress(ValueError, OSError):
                previous_handlers[sig] = signal.getsignal(sig)
                signal.signal(sig, handle_signal)
        try:
            report = uploader.upload_path(args.source, progress=tui.progress if tui else None)
        except KeyboardInterrupt:
            report = UploadReport(cancelled=True)
        except UploadSourceError as exc:
            if tui is not None:
                tui.fail(str(exc))
            else:
                print(f"ERROR: {exc}", file=self.stderr)
            return 1
        finally:
            for sig, handler in previous_handlers.items():
                with contextlib.suppress(ValueError, OSError):
                    signal.signal(sig, handler)
        if tui is not None:
            tui.finish(report)
        else:
            self._print_report(report)
        return 0 if (report.success or report.cancelled) else 1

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
        if report.cancelled:
            print("--> interrupted: completed files were kept", file=self.stdout)
        print(
            f"Summary: {report.uploaded_count} uploaded, {report.skipped_count} skipped, "
            f"{report.ignored_count} ignored, {report.failed_count} failed",
            file=self.stdout,
        )
        if report.failed:
            print(f"Failed files ({report.failed_count}):", file=self.stderr)
            for failure in report.failed:
                print(f"  {failure.source}: {failure.error}", file=self.stderr)


def main(argv: Sequence[str] | None = None) -> int:
    """Module entry point: ``python -m ukukhumbula.upload ...``."""
    return UploadCommand(argv).run()


if __name__ == "__main__":
    raise SystemExit(main())
