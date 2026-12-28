"""Generic photo uploader/import service (reusable by the CLI and a future web app).

Classes are independent of argparse and the filesystem UI: `PhotoUploader` accepts a
source directory/file path, raw bytes or a Pillow image, converts each photo to the
configured e-Paper display's resolution/palette with optional adjustments, writes a
PNG into the slideshow `photos/` folder and inserts its metadata row in SQLite.
"""

from __future__ import annotations

import io
import json
import logging
import math
import os
import re
import signal
import subprocess
import sys
import tempfile
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import BinaryIO

from PIL import Image, ImageEnhance, ImageOps, UnidentifiedImageError

from .config import Config, DisplayConfig
from .epaper import (
    DEFAULT_DITHER,
    SEVEN_COLOR_PALETTE,
    SIX_COLOR_PALETTE,
    icc_to_srgb,
    normalize_dither,
    quantize_to_device_palette,
    quantize_to_palette,
)
from .panel import BWR_PALETTE as _PANEL_BWR_PALETTE
from .panel import inspect_driver
from .photo_library import (
    ensure_library,
    get_photo_id,
    open_library,
    register_photo,
    reset_photo_library,
)

log = logging.getLogger("ukukhumbula.uploader")

# Supported input file extensions (lower-case). Pillow handles the first group;
# HEIC/HEIF/AVIF needs pillow-heif and RAW/DNG needs rawpy (installed on the Pi by
# scripts/rpi/install-deps.sh into .deps/).
PILLOW_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".jpg",
        ".jpeg",
        ".jpe",
        ".png",
        ".webp",
        ".bmp",
        ".dib",
        ".gif",
        ".tif",
        ".tiff",
        ".ppm",
        ".pgm",
        ".pbm",
        ".pnm",
        ".tga",
        ".pcx",
        ".ico",
        ".dds",
        ".jp2",
    }
)
HEIF_EXTENSIONS: frozenset[str] = frozenset({".heic", ".heif", ".hif", ".avif"})
RAW_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".dng",
        ".cr2",
        ".cr3",
        ".crw",
        ".nef",
        ".nrw",
        ".arw",
        ".srf",
        ".sr2",
        ".orf",
        ".rw2",
        ".raf",
        ".pef",
        ".srw",
        ".3fr",
        ".erf",
        ".kdc",
        ".dcr",
        ".mrw",
        ".x3f",
        ".iiq",
        ".rwl",
        ".raw",
    }
)
SUPPORTED_EXTENSIONS: frozenset[str] = PILLOW_EXTENSIONS | HEIF_EXTENSIONS | RAW_EXTENSIONS


class UploadError(RuntimeError):
    """Base error for photo upload/conversion failures."""


class UploadSourceError(UploadError):
    """The provided source directory/file does not exist or cannot be read."""


class ImageLoadError(UploadError):
    """A source image could not be decoded (missing optional codec, bad file, ...)."""


class VerticalPhotoError(UploadError):
    """A portrait/vertical source photo was intentionally skipped."""


class DisplayFormat(str, Enum):
    """Target image format derived from the configured display's colour mode."""

    MONO = "mono"
    BWR = "bwr"
    GRAY4 = "gray4"
    COLOR6 = "color6"
    COLOR7 = "color7"
    PALETTE = "palette"
    RGB = "rgb"


@dataclass(frozen=True)
class ImageAdjustments:
    """User-tunable image enhancements applied before saving for the display."""

    brightness: float = 1.0
    contrast: float = 1.0
    sharpness: float = 1.0
    saturation: float = 1.0

    def validate(self) -> None:
        """Raise ValueError unless all factors are finite and >= 0."""
        for name in ("brightness", "contrast", "sharpness", "saturation"):
            value = float(getattr(self, name))
            if not math.isfinite(value) or value < 0:
                raise ValueError(f"{name} must be a finite number >= 0, got {value!r}")

    def apply(self, image: Image.Image) -> Image.Image:
        """Return an RGB copy with colour/brightness/contrast/sharpness applied."""
        self.validate()
        result = image.convert("RGB")
        if self.saturation != 1.0:
            result = ImageEnhance.Color(result).enhance(self.saturation)
        if self.brightness != 1.0:
            result = ImageEnhance.Brightness(result).enhance(self.brightness)
        if self.contrast != 1.0:
            result = ImageEnhance.Contrast(result).enhance(self.contrast)
        if self.sharpness != 1.0:
            result = ImageEnhance.Sharpness(result).enhance(self.sharpness)
        return result


class ImageFormatSupport:
    """Recognised input extensions grouped by decoder backend."""

    @staticmethod
    def extension(filename: str | Path) -> str:
        return Path(filename).suffix.lower()

    @classmethod
    def is_supported(cls, filename: str | Path) -> bool:
        return cls.extension(filename) in SUPPORTED_EXTENSIONS

    @classmethod
    def supported_extensions(cls) -> tuple[str, ...]:
        return tuple(sorted(SUPPORTED_EXTENSIONS))


class SourceImageLoader:
    """Decode any supported source (path/bytes/file-like/Pillow image) into RGB."""

    def load(
        self,
        source: Path | str | bytes | BinaryIO | Image.Image,
        *,
        filename: str | None = None,
    ) -> Image.Image:
        """Load `source` as an upright RGB Pillow image."""
        if isinstance(source, Image.Image):
            return source.convert("RGB")
        path: Path | None = None
        if isinstance(source, (str, Path)):
            path = Path(source)
            if not path.is_file():
                raise UploadSourceError(f"file not found: {path}")
            name = filename or path.name
        elif isinstance(source, bytes):
            name = filename or ""
        else:
            name = filename or getattr(source, "name", "") or ""
        ext = ImageFormatSupport.extension(name)
        if ext in RAW_EXTENSIONS:
            raw_source: Path | bytes
            if path is not None:
                raw_source = path
            elif isinstance(source, bytes):
                raw_source = source
            else:
                raw_source = source.read()
            return self._load_raw(raw_source, name, ext)
        data: bytes
        if path is not None:
            data = path.read_bytes()
        elif isinstance(source, bytes):
            data = source
        else:
            data = source.read()
        if ext in HEIF_EXTENSIONS:
            self._ensure_heif(name)
        return self._open_pillow(data, name)

    @staticmethod
    def _ensure_heif(name: str) -> None:
        try:
            import pillow_heif
        except ImportError as exc:
            raise ImageLoadError(
                f"HEIC/HEIF/AVIF support for '{name}' needs the optional 'pillow-heif' "
                "package; run 'bash scripts/rpi/install-deps.sh' on the Pi "
                "(or 'uv sync --extra formats' in development)."
            ) from exc
        pillow_heif.register_heif_opener()

    @staticmethod
    def _open_pillow(data: bytes, name: str) -> Image.Image:
        image: Image.Image | None = None
        try:
            image = Image.open(io.BytesIO(data))
            source_icc = image.info.get("icc_profile")
            orientation = image.getexif().get(274, 1)
            width, height = image.size
            if orientation in (5, 6, 7, 8):
                width, height = height, width
            if height > width:
                raise VerticalPhotoError(
                    f"vertical photo skipped: {name or 'input'} ({width}x{height}); "
                    "only landscape (width >= height) photos are supported"
                )
            image.load()
            if orientation not in (1, None):
                oriented = ImageOps.exif_transpose(image)
                image.close()
                image = oriented
            if image.mode != "RGB":
                converted = image.convert("RGB")
                image.close()
                image = converted
            if source_icc:
                image._ukk_icc_profile = source_icc  # type: ignore[attr-defined]
            return image
        except VerticalPhotoError:
            if image is not None:
                image.close()
            raise
        except (UnidentifiedImageError, OSError, ValueError) as exc:
            if image is not None:
                image.close()
            raise ImageLoadError(f"cannot decode image '{name or 'input'}': {exc}") from exc

    def _load_raw(self, source: Path | bytes, name: str, ext: str) -> Image.Image:
        try:
            import rawpy
        except ImportError as exc:
            raise ImageLoadError(
                f"RAW/DNG support for '{name}' needs the optional 'rawpy' package; "
                "run 'bash scripts/rpi/install-deps.sh' on the Pi "
                "(or 'uv sync --extra formats' in development)."
            ) from exc
        temp_path: Path | None = None
        try:
            if isinstance(source, bytes):
                fd, temp_name = tempfile.mkstemp(suffix=ext or ".raw")
                os.close(fd)
                temp_path = Path(temp_name)
                temp_path.write_bytes(source)
                source_path = temp_path
            else:
                source_path = source
            with rawpy.imread(str(source_path)) as raw:
                rgb = raw.postprocess(use_camera_wb=True)
            try:
                return Image.fromarray(rgb).convert("RGB")
            except Exception as exc:
                raise ImageLoadError(f"cannot decode RAW photo '{name}': {exc}") from exc
        except ImageLoadError:
            raise
        except Exception as exc:
            raise ImageLoadError(f"cannot decode RAW photo '{name}': {exc}") from exc
        finally:
            if temp_path is not None:
                temp_path.unlink(missing_ok=True)


class DisplayImageConverter:
    """Convert an image to the configured panel's size and colour-capability format."""

    COLOR6_PALETTE: tuple[tuple[int, int, int], ...] = SIX_COLOR_PALETTE
    COLOR7_PALETTE: tuple[tuple[int, int, int], ...] = SEVEN_COLOR_PALETTE
    BWR_PALETTE: tuple[tuple[int, int, int], ...] = _PANEL_BWR_PALETTE
    GRAY4_PALETTE: tuple[tuple[int, int, int], ...] = (
        (0, 0, 0),
        (128, 128, 128),
        (192, 192, 192),
        (255, 255, 255),
    )

    def __init__(
        self,
        display: DisplayConfig,
        adjustments: ImageAdjustments | None = None,
        *,
        dither: str = DEFAULT_DITHER,
    ) -> None:
        self.display = display
        self.adjustments = adjustments or ImageAdjustments()
        self.dither = normalize_dither(dither)
        self._capabilities = inspect_driver(display.driver)
        self._format, self._palette = self._resolve_format()

    @staticmethod
    def _format_for_palette(palette: tuple[tuple[int, int, int], ...]) -> DisplayFormat:
        colors = set(palette)
        if len(palette) == 2 and colors <= {(0, 0, 0), (255, 255, 255)}:
            return DisplayFormat.MONO
        if len(palette) == 3 and colors == {(0, 0, 0), (255, 255, 255), (255, 0, 0)}:
            return DisplayFormat.BWR
        if len(palette) == 6:
            return DisplayFormat.COLOR6
        if len(palette) == 7:
            return DisplayFormat.COLOR7
        return DisplayFormat.PALETTE

    def _resolve_format(self) -> tuple[DisplayFormat, tuple[tuple[int, int, int], ...] | None]:
        mode = self.display.color_mode
        if mode == "mono":
            return DisplayFormat.MONO, None
        if mode == "bwr":
            return DisplayFormat.BWR, self.BWR_PALETTE
        if mode == "gray4":
            return DisplayFormat.GRAY4, self.GRAY4_PALETTE
        palette = self._capabilities.palette
        if mode == "color":
            if palette:
                return self._format_for_palette(palette), palette
            return DisplayFormat.RGB, None
        if self._capabilities.two_plane:
            return DisplayFormat.BWR, self.BWR_PALETTE
        if palette:
            return self._format_for_palette(palette), palette
        if self._capabilities.monochrome:
            return DisplayFormat.MONO, None
        return DisplayFormat.RGB, None

    @property
    def format(self) -> DisplayFormat:
        return self._format

    @property
    def palette(self) -> tuple[tuple[int, int, int], ...] | None:
        return self._palette

    def convert(self, image: Image.Image) -> Image.Image:
        """Resize/crop to the panel, apply adjustments and convert to panel colours."""
        self.adjustments.validate()
        size = (self.display.width, self.display.height)
        # Center-crop/fit (no stretching): differently sized landscape photos are
        # cropped around the centre to fill the panel resolution. Avoid an extra
        # full-size RGB copy when the source image is already RGB (saves memory on
        # low-RAM Pis processing large camera images).
        rgb = image if image.mode == "RGB" else image.convert("RGB")
        fitted = ImageOps.fit(rgb, size, method=Image.Resampling.LANCZOS, centering=(0.5, 0.5))
        if rgb is not image:
            rgb.close()
        icc_profile = getattr(image, "_ukk_icc_profile", None) or image.info.get("icc_profile")
        if icc_profile:
            converted = icc_to_srgb(fitted, icc_profile)
            if converted is not fitted:
                fitted.close()
                fitted = converted
        adjusted = self.adjustments.apply(fitted)
        fitted.close()
        target = self.format
        if target is DisplayFormat.MONO:
            return (
                adjusted.convert("L")
                .convert("1", dither=Image.Dither.FLOYDSTEINBERG)
                .convert("RGB")
            )
        if target is DisplayFormat.BWR:
            result = quantize_to_palette(adjusted, self.BWR_PALETTE, dither="floyd", metric="rgb")
            adjusted.close()
            return result
        if target is DisplayFormat.GRAY4:
            result = quantize_to_palette(adjusted, self.GRAY4_PALETTE, dither="floyd", metric="rgb")
            adjusted.close()
            return result
        if target in (DisplayFormat.COLOR6, DisplayFormat.COLOR7, DisplayFormat.PALETTE):
            palette = self._palette or self.COLOR7_PALETTE
            metric = "e6" if len(palette) <= 6 else "rgb"
            result = quantize_to_device_palette(
                adjusted, palette, dither=self.dither, metric=metric
            )
            adjusted.close()
            return result
        return adjusted

    @staticmethod
    def _quantize_palette(
        image: Image.Image, rgb_palette: tuple[tuple[int, int, int], ...]
    ) -> Image.Image:
        flat = [channel for colour in rgb_palette for channel in colour]
        palette = Image.new("P", (1, 1))
        palette.putpalette(flat + [0, 0, 0] * (256 - len(rgb_palette)))
        return (
            image.convert("RGB")
            .quantize(palette=palette, dither=Image.Dither.FLOYDSTEINBERG)
            .convert("RGB")
        )

    @staticmethod
    def detect_two_plane_driver(driver: str) -> bool:
        """Detect a two-buffer B/W/Red driver from its source without hardware import."""
        return inspect_driver(driver).two_plane


@dataclass(frozen=True)
class UploadedPhoto:
    """One successfully converted and stored photo."""

    photo_id: int
    source: str
    filename: str
    row_inserted: bool


@dataclass(frozen=True)
class UploadFailure:
    """One source file that could not be read/uploaded."""

    source: str
    error: str


@dataclass(frozen=True)
class UploadSkipped:
    """One source file intentionally skipped (e.g. vertical photo)."""

    source: str
    reason: str


@dataclass(frozen=True)
class UploadReport:
    """Result of an upload directory/batch."""

    uploaded: tuple[UploadedPhoto, ...] = ()
    skipped: tuple[UploadSkipped, ...] = ()
    ignored: tuple[str, ...] = ()
    failed: tuple[UploadFailure, ...] = ()

    @property
    def uploaded_count(self) -> int:
        return len(self.uploaded)

    @property
    def skipped_count(self) -> int:
        return len(self.skipped)

    @property
    def ignored_count(self) -> int:
        return len(self.ignored)

    @property
    def failed_count(self) -> int:
        return len(self.failed)

    @property
    def success(self) -> bool:
        return not self.failed and bool(self.uploaded or self.skipped)


class PhotoUploader:
    """Convert and import photos into the slideshow `photos/` folder + SQLite library.

    Generic and UI-independent so a future web uploader can call `upload_bytes()` or
    `upload_image()` directly while the CLI calls `upload_path()`.
    """

    def __init__(
        self,
        *,
        display: DisplayConfig,
        photos_dir: str | Path,
        db_path: str | Path,
        adjustments: ImageAdjustments | None = None,
        overwrite: bool = False,
        recursive: bool = False,
        loader: SourceImageLoader | None = None,
        isolate_files: bool = False,
        fresh: bool = False,
        dither: str = DEFAULT_DITHER,
    ) -> None:
        self.display = display
        self.photos_dir = Path(photos_dir)
        self.db_path = Path(db_path)
        self.overwrite = overwrite
        self.recursive = recursive
        self.isolate_files = isolate_files
        self.fresh = fresh
        self.dither = normalize_dither(dither)
        self.loader = loader or SourceImageLoader()
        self.converter = DisplayImageConverter(display, adjustments, dither=self.dither)

    @classmethod
    def from_config(
        cls,
        config: Config,
        *,
        adjustments: ImageAdjustments | None = None,
        overwrite: bool = False,
        recursive: bool = False,
        isolate_files: bool = False,
        fresh: bool = False,
        dither: str = DEFAULT_DITHER,
    ) -> PhotoUploader:
        return cls(
            display=config.display,
            photos_dir=config.slideshow.photos_dir,
            db_path=config.slideshow.db_path,
            adjustments=adjustments,
            overwrite=overwrite,
            recursive=recursive,
            isolate_files=isolate_files,
            fresh=fresh,
            dither=dither,
        )

    def reset_library(self) -> int:
        """Clear existing photos and metadata rows (used by fresh-start mode)."""
        connection = open_library(self.db_path)
        try:
            removed = reset_photo_library(connection, self.photos_dir)
        finally:
            connection.close()
        log.info("uploader: reset photo library (removed %d existing photo files)", removed)
        return removed

    def upload_path(
        self,
        source: str | Path,
        *,
        progress: Callable[[int, int, str], None] | None = None,
    ) -> UploadReport:
        """Upload a single file or every supported image in a directory.

        `progress(index, total, name)` is called before each source file is processed.
        """
        path = Path(source)
        if not path.exists():
            raise UploadSourceError(f"source path not found: {path}")
        if path.is_dir():
            return self.upload_directory(path, progress=progress)
        if not path.is_file():
            raise UploadSourceError(f"source path is not a file or directory: {path}")
        if progress is not None:
            progress(1, 1, path.name)
        if self.fresh:
            self.reset_library()
        outcome = self._attempt_file(path)
        if isinstance(outcome, UploadedPhoto):
            return UploadReport(uploaded=(outcome,))
        if isinstance(outcome, UploadSkipped):
            return UploadReport(skipped=(outcome,))
        return UploadReport(failed=(outcome,))

    def upload_directory(
        self,
        directory: str | Path,
        *,
        progress: Callable[[int, int, str], None] | None = None,
    ) -> UploadReport:
        """Convert and upload all supported files in a directory (optionally recursive)."""
        root = Path(directory)
        if not root.is_dir():
            raise UploadSourceError(f"source directory not found: {root}")
        if self.fresh:
            self.reset_library()
        candidates = self._scan_directory(root)
        uploaded: list[UploadedPhoto] = []
        skipped: list[UploadSkipped] = []
        ignored: list[str] = []
        failed: list[UploadFailure] = []
        total = len(candidates)
        for index, path in enumerate(candidates, start=1):
            if progress is not None:
                progress(index, total, path.name)
            if not ImageFormatSupport.is_supported(path.name):
                ignored.append(str(path))
                continue
            outcome = self._attempt_file(path)
            if isinstance(outcome, UploadedPhoto):
                uploaded.append(outcome)
            elif isinstance(outcome, UploadSkipped):
                log.info("uploader: skipped %s (%s)", path, outcome.reason)
                skipped.append(outcome)
            else:
                failed.append(outcome)
        return UploadReport(
            uploaded=tuple(uploaded),
            skipped=tuple(skipped),
            ignored=tuple(ignored),
            failed=tuple(failed),
        )

    def _attempt_file(self, path: Path) -> UploadedPhoto | UploadSkipped | UploadFailure:
        if self.isolate_files and self.loader.__class__ is SourceImageLoader:
            return self._attempt_file_isolated(path)
        try:
            return self.upload_file(path)
        except VerticalPhotoError as exc:
            return UploadSkipped(str(path), str(exc))
        except Exception as exc:
            error = _failure_reason(exc)
            log.info("uploader: failed %s: %s", path, error)
            return UploadFailure(str(path), error)

    def _worker_payload(self, path: Path) -> dict[str, object]:
        adjustments = self.converter.adjustments
        return {
            "path": str(path),
            "display": {
                "driver": self.display.driver,
                "width": self.display.width,
                "height": self.display.height,
                "color_mode": self.display.color_mode,
            },
            "photos_dir": str(self.photos_dir),
            "db_path": str(self.db_path),
            "adjustments": {
                "brightness": adjustments.brightness,
                "contrast": adjustments.contrast,
                "sharpness": adjustments.sharpness,
                "saturation": adjustments.saturation,
            },
            "overwrite": self.overwrite,
            "dither": self.dither,
        }

    def _attempt_file_isolated(self, path: Path) -> UploadedPhoto | UploadSkipped | UploadFailure:
        payload = self._worker_payload(path)
        try:
            completed = subprocess.run(
                [sys.executable, "-m", "ukukhumbula.uploader"],
                input=json.dumps(payload),
                text=True,
                capture_output=True,
                timeout=300,
                check=False,
            )
        except subprocess.TimeoutExpired:
            error = "processing timed out after 300 seconds"
            log.info("uploader: failed %s: %s", path, error)
            return UploadFailure(str(path), error)
        except Exception as exc:
            error = _failure_reason(exc)
            log.info("uploader: failed %s: %s", path, error)
            return UploadFailure(str(path), error)
        if completed.returncode != 0:
            error = _worker_exit_reason(completed.returncode, completed.stderr)
            log.info("uploader: failed %s: %s", path, error)
            return UploadFailure(str(path), error)
        output = completed.stdout.strip()
        try:
            result = json.loads(output.splitlines()[-1] if output else "")
        except (ValueError, IndexError):
            error = "worker returned invalid result"
            if completed.stderr.strip():
                error = f"{error}: {completed.stderr.strip()[-200:]}"
            log.info("uploader: failed %s: %s", path, error)
            return UploadFailure(str(path), error)
        status = result.get("status") if isinstance(result, dict) else None
        if status == "uploaded":
            photo = UploadedPhoto(
                photo_id=int(result["photo_id"]),
                source=str(path),
                filename=str(result["filename"]),
                row_inserted=bool(result["row_inserted"]),
            )
            log.info(
                "uploader: uploaded id=%d %s -> %s (row_inserted=%s)",
                photo.photo_id,
                photo.source,
                photo.filename,
                photo.row_inserted,
            )
            return photo
        if status == "skipped":
            return UploadSkipped(str(path), str(result.get("reason", "skipped")))
        error = (
            str(result.get("error", "worker failed"))
            if isinstance(result, dict)
            else "worker failed"
        )
        log.info("uploader: failed %s: %s", path, error)
        return UploadFailure(str(path), error)

    def upload_file(self, path: str | Path) -> UploadedPhoto:
        """Convert and upload one file; raises UploadError on failure.

        Vertical (portrait, height > width) photos raise `VerticalPhotoError` so the
        caller can skip them with a message.
        """
        source = Path(path)
        image = self.loader.load(source)
        try:
            self._reject_vertical(image, source.name)
            return self._store_converted(image, source.name, str(source))
        finally:
            image.close()

    def upload_bytes(self, data: bytes, filename: str) -> UploadedPhoto:
        """Convert/upload raw bytes with a filename (e.g. from a web upload form)."""
        image = self.loader.load(data, filename=filename)
        try:
            self._reject_vertical(image, filename)
            return self._store_converted(image, filename, filename)
        finally:
            image.close()

    def upload_image(self, image: Image.Image, filename: str) -> UploadedPhoto:
        """Convert/upload an already-decoded Pillow image (e.g. from a web worker)."""
        self._reject_vertical(image, filename)
        return self._store_converted(image, filename, filename)

    @staticmethod
    def _reject_vertical(image: Image.Image, name: str) -> None:
        """Skip portrait/vertical photos (height > width) with a clear message."""
        if image.height > image.width:
            raise VerticalPhotoError(
                f"vertical photo skipped: {name} ({image.width}x{image.height}); "
                "only landscape (width >= height) photos are supported"
            )

    def _scan_directory(self, root: Path) -> list[Path]:
        entries: Iterable[Path]
        if self.recursive:
            entries = (
                path
                for path in root.rglob("*")
                if not any(part.startswith(".") for part in path.relative_to(root).parts)
            )
        else:
            entries = (path for path in root.iterdir() if not path.name.startswith("."))
        return sorted(path for path in entries if path.is_file())

    def _store_converted(
        self, image: Image.Image, original_name: str, source_label: str
    ) -> UploadedPhoto:
        converted = self.converter.convert(image)
        connection = ensure_library(self.db_path, self.photos_dir)
        try:
            target_name = self._choose_target_name(original_name)
            self._save_bmp(converted, self.photos_dir / target_name)
            inserted = register_photo(connection, target_name)
            photo_id = get_photo_id(connection, target_name)
        finally:
            connection.close()
        if photo_id is None:  # pragma: no cover - defensive; register_photo guarantees row
            raise UploadError(f"photo metadata row missing after save: {target_name}")
        log.info(
            "uploader: uploaded id=%d %s -> %s (row_inserted=%s)",
            photo_id,
            source_label,
            target_name,
            inserted,
        )
        return UploadedPhoto(
            photo_id=photo_id,
            source=source_label,
            filename=target_name,
            row_inserted=inserted,
        )

    def _choose_target_name(self, original_name: str) -> str:
        stem = self._sanitise_stem(original_name)
        candidate = f"{stem}.bmp"
        if self.overwrite or not (self.photos_dir / candidate).exists():
            return candidate
        index = 2
        while (self.photos_dir / f"{stem}_{index}.bmp").exists():
            index += 1
        return f"{stem}_{index}.bmp"

    @staticmethod
    def _sanitise_stem(filename: str) -> str:
        stem = Path(filename).stem
        cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", stem).strip("._-")
        return cleaned[:80] or "photo"

    @staticmethod
    def _save_bmp(image: Image.Image, target: Path) -> None:
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, temp_name = tempfile.mkstemp(dir=target.parent, prefix=".upload-", suffix=".bmp.tmp")
        os.close(fd)
        temp_path = Path(temp_name)
        try:
            # Save as 24-bit RGB BMP, matching Waveshare's photo production workflow.
            image.convert("RGB").save(temp_path, format="BMP")
            os.replace(temp_path, target)
            target.chmod(0o644)
        finally:
            temp_path.unlink(missing_ok=True)

    @staticmethod
    def supported_extensions() -> tuple[str, ...]:
        return ImageFormatSupport.supported_extensions()


def _failure_reason(exc: Exception) -> str:
    if isinstance(exc, MemoryError):
        return "out of memory while processing image (image likely too large)"
    if isinstance(exc, UploadError):
        return str(exc)
    return f"{type(exc).__name__}: {exc}"


def _worker_exit_reason(returncode: int, stderr: str) -> str:
    if returncode < 0:
        sig = -returncode
        try:
            name = signal.Signals(sig).name
        except ValueError:
            name = f"signal {sig}"
        message = f"worker process killed by {name} (exit {returncode})"
        if sig in (signal.SIGKILL, signal.SIGSEGV):
            message += " - image likely too large / out of memory"
    else:
        message = f"worker process exited with code {returncode}"
    tail = (stderr or "").strip()[-300:]
    if tail:
        message = f"{message}: {tail}"
    return message


def _run_worker() -> None:
    """Run one isolated file upload from JSON on stdin and print JSON result."""
    logging.basicConfig(stream=sys.stderr, level=logging.CRITICAL)
    source = ""
    try:
        payload = json.loads(sys.stdin.read())
        source = str(payload["path"])
        display_data = payload["display"]
        display = DisplayConfig(
            driver=str(display_data["driver"]),
            width=int(display_data["width"]),
            height=int(display_data["height"]),
            color_mode=str(display_data.get("color_mode", "auto")),
        )
        adjustments = ImageAdjustments(
            **{
                key: float(value)
                for key, value in (payload.get("adjustments") or {}).items()
                if key in ("brightness", "contrast", "sharpness", "saturation")
            }
        )
        uploader = PhotoUploader(
            display=display,
            photos_dir=str(payload["photos_dir"]),
            db_path=str(payload["db_path"]),
            adjustments=adjustments,
            overwrite=bool(payload.get("overwrite", False)),
            dither=str(payload.get("dither", DEFAULT_DITHER)),
        )
        try:
            photo = uploader.upload_file(source)
        except VerticalPhotoError as exc:
            result: dict[str, object] = {
                "status": "skipped",
                "source": source,
                "reason": str(exc),
            }
        except Exception as exc:
            result = {"status": "failed", "source": source, "error": _failure_reason(exc)}
        else:
            result = {
                "status": "uploaded",
                "photo_id": photo.photo_id,
                "filename": photo.filename,
                "row_inserted": photo.row_inserted,
            }
    except Exception as exc:
        result = {"status": "failed", "source": source, "error": _failure_reason(exc)}
    print(json.dumps(result), flush=True)


if __name__ == "__main__":
    _run_worker()
