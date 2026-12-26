"""Photo file discovery and image preparation for the e-Paper panel."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageOps

SUPPORTED_PHOTO_EXTENSIONS = frozenset(
    {".jpg", ".jpeg", ".png", ".bmp", ".gif", ".webp", ".tif", ".tiff"}
)


def scan_photos(photos_dir: str | Path) -> list[Path]:
    """Return supported photo files in `photos_dir`, sorted by filename."""
    directory = Path(photos_dir)
    if not directory.is_dir():
        return []
    return sorted(
        path
        for path in directory.iterdir()
        if path.is_file()
        and not path.name.startswith(".")
        and path.suffix.lower() in SUPPORTED_PHOTO_EXTENSIONS
    )


def load_photo(path: str | Path, size: tuple[int, int]) -> Image.Image:
    """Load a photo, honour EXIF orientation and crop/fill it to the panel size."""
    with Image.open(path) as image:
        oriented = ImageOps.exif_transpose(image)
        return ImageOps.fit(oriented.convert("RGB"), size, method=Image.Resampling.LANCZOS)
