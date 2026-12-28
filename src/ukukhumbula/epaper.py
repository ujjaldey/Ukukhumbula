"""Waveshare e-Paper colour palettes and photo-quality dithering.

Palettes are taken from Waveshare's ``E-PAPER-ACT.zip`` colour sheets:

* ``6-color.act`` for the 6-colour E Ink Spectra 6 / E6 panels such as the
  7.3inch e-Paper HAT (E) (``epd7in3e``): black, white, yellow, red, blue, green.
* ``N-color.act`` / the 7-colour driver palette for 7-colour ACeP panels.

The recommended Waveshare photo workflow (Photoshop Save for Web with the matching
``.act`` table + diffusion dithering, then 24-bit BMP output) is implemented here.
Atkinson dithering is also offered because it produces a cleaner, less speckled
image on E6 photo frames; Floyd-Steinberg is the classic Waveshare recommendation.
"""

from __future__ import annotations

import io
import logging
from functools import lru_cache

import numpy as np
from PIL import Image

try:
    from PIL import ImageCms
except ImportError:  # pragma: no cover - Pillow normally includes ImageCms
    ImageCms = None  # type: ignore[assignment]

log = logging.getLogger("ukukhumbula.epaper")

# Recommended e-ink photo defaults (the e-ink gamut is muted; slight over-saturation
# on screen looks closer to the final panel photo; these match the earlier
# Memorias image processor and PhotoPainter E6 recommendations).
DEFAULT_BRIGHTNESS = 1.0
DEFAULT_CONTRAST = 1.2
DEFAULT_SATURATION = 1.3
DEFAULT_SHARPNESS = 1.3
DEFAULT_DITHER = "atkinson"


def icc_to_srgb(image: Image.Image, icc_profile: bytes | None) -> Image.Image:
    """Convert a small image from its embedded ICC profile (e.g. Display P3) to sRGB."""
    if not icc_profile or ImageCms is None:
        return image
    try:
        source_profile = ImageCms.ImageCmsProfile(io.BytesIO(icc_profile))
        description = (ImageCms.getProfileDescription(source_profile) or "").lower()
        if "srgb" in description and "p3" not in description:
            return image
        srgb_profile = ImageCms.createProfile("sRGB")
        return ImageCms.profileToProfile(
            image.convert("RGB"), source_profile, srgb_profile, outputMode="RGB"
        )
    except Exception as exc:  # corrupt/unsupported embedded profile: keep source pixels
        log.debug("could not apply embedded ICC profile: %s", exc)
        return image


# Exact RGB colours from Waveshare 6-color.act (EPD7IN3E / E6 full colour: 6 inks).
SIX_COLOR_PALETTE: tuple[tuple[int, int, int], ...] = (
    (0, 0, 0),  # black
    (255, 255, 255),  # white
    (255, 255, 0),  # yellow
    (255, 0, 0),  # red
    (0, 0, 255),  # blue
    (0, 255, 0),  # green
)

# Current 7-colour ACeP palette (N-color.act colours, driver index order).
SEVEN_COLOR_PALETTE: tuple[tuple[int, int, int], ...] = (
    (0, 0, 0),  # black
    (255, 255, 255),  # white
    (0, 255, 0),  # green
    (0, 0, 255),  # blue
    (255, 0, 0),  # red
    (255, 255, 0),  # yellow
    (255, 128, 0),  # orange
)

# Measured display appearance used as the dithering/color-matching targets;
# exported pixels are still the pure device colours above. Based on epdoptimize's
# measured Spectra 6 (`aitjcize-spectra6`) and ACeP/Gallery (`acep`) palettes.
E6_CALIBRATED_PALETTE: tuple[tuple[int, int, int], ...] = (
    (2, 2, 2),  # black   #020202
    (190, 200, 200),  # white   #BEC8C8
    (205, 202, 0),  # yellow  #CDCA00
    (135, 19, 0),  # red     #871300
    (5, 64, 158),  # blue    #05409E
    (39, 102, 60),  # green   #27663C
)

ACEP_CALIBRATED_PALETTE: tuple[tuple[int, int, int], ...] = (
    (25, 30, 33),  # black   #191E21
    (241, 241, 241),  # white   #F1F1F1
    (83, 164, 40),  # green   #53A428
    (49, 49, 143),  # blue    #31318F
    (210, 14, 19),  # red     #D20E13
    (243, 207, 17),  # yellow  #F3CF11
    (184, 94, 28),  # orange  #B85E1C
)

DITHER_METHODS = ("atkinson", "floyd", "none")


def normalize_dither(value: str) -> str:
    """Return a canonical dither method name, raising ValueError if unknown."""
    normalized = str(value).strip().lower().replace("_", "-")
    aliases = {
        "atkinson": "atkinson",
        "floyd": "floyd",
        "floyd-steinberg": "floyd",
        "floydsteinberg": "floyd",
        "fs": "floyd",
        "none": "none",
        "off": "none",
    }
    if normalized not in aliases:
        raise ValueError(f"dither must be one of {', '.join(DITHER_METHODS)}, got {value!r}")
    return aliases[normalized]


@lru_cache(maxsize=8)
def _nearest_lut(palette: tuple[tuple[int, int, int], ...], metric: str) -> list[int]:
    """6-bit RGB -> nearest palette index lookup table (fast pure-Python dithering)."""
    vals = np.arange(64, dtype=np.float32) * (255.0 / 63.0)
    grid = np.stack(np.meshgrid(vals, vals, vals, indexing="ij"), axis=-1).reshape(-1, 3)
    pal = np.asarray(palette, dtype=np.float32)
    diff = grid[:, None, :] - pal[None, :, :]
    if metric == "e6":
        # Ported from the E6 converter community metric: hue errors weigh more than
        # small luminance errors, with extra weight on blue/green to offset the muted
        # e-ink pigments.
        rgb_dist = (
            diff[..., 0] ** 2 * 0.250 + diff[..., 1] ** 2 * 0.350 + diff[..., 2] ** 2 * 0.400
        ) * (0.75 / (255.0 * 255.0))
        grid_luma = (grid[:, 0] * 250.0 + grid[:, 1] * 350.0 + grid[:, 2] * 400.0) / (
            255.0 * 1000.0
        )
        pal_luma = (pal[:, 0] * 250.0 + pal[:, 1] * 350.0 + pal[:, 2] * 400.0) / (255.0 * 1000.0)
        luma_dist = (grid_luma[:, None] - pal_luma[None, :]) ** 2
        total = 1.5 * rgb_dist + 0.60 * luma_dist
    else:
        total = (diff * diff).sum(axis=2)
    return total.argmin(axis=1).astype(np.uint8).ravel().tolist()


def atlas_palette_image(palette: tuple[tuple[int, int, int], ...]) -> Image.Image:
    """Create a Pillow palette image for ``quantize(palette=...)``."""
    flat = [channel for color in palette for channel in color]
    image = Image.new("P", (1, 1))
    image.putpalette(flat + [0, 0, 0] * (256 - len(palette)))
    return image


def _palette_rgb_table(palette: tuple[tuple[int, int, int], ...]) -> np.ndarray:
    return np.asarray(palette, dtype=np.uint8)


def atkinson_dither(
    image: Image.Image,
    palette: tuple[tuple[int, int, int], ...],
    *,
    metric: str = "rgb",
) -> Image.Image:
    """Atkinson error-diffusion dithering to exact palette RGB values.

    Forward-only localized diffusion (right, bottom-left, bottom, bottom-right,
    1/8 each; total error 5/8) gives a cleaner, less noisy photo than full
    Floyd-Steinberg while preserving edges and contrast.
    """
    src = np.asarray(image.convert("RGB"), dtype=np.uint8)
    height, width, _ = src.shape
    rr = src[:, :, 0].astype(np.float64).ravel().tolist()
    gg = src[:, :, 1].astype(np.float64).ravel().tolist()
    bb = src[:, :, 2].astype(np.float64).ravel().tolist()
    lut = _nearest_lut(palette, metric)
    pal = [tuple(int(c) for c in color) for color in palette]
    flat_out = [0] * (height * width)
    for y in range(height):
        base = y * width
        next_base = base + width
        last_row = y + 1 >= height
        for x in range(width):
            i = base + x
            r = rr[i]
            g = gg[i]
            b = bb[i]
            ri = 0 if r <= 0 else (63 if r >= 255 else int(r * 63.0 / 255.0 + 0.5))
            gi = 0 if g <= 0 else (63 if g >= 255 else int(g * 63.0 / 255.0 + 0.5))
            bi = 0 if b <= 0 else (63 if b >= 255 else int(b * 63.0 / 255.0 + 0.5))
            ri = min(63, max(0, ri))
            gi = min(63, max(0, gi))
            bi = min(63, max(0, bi))
            idx = lut[(ri * 64 + gi) * 64 + bi]
            flat_out[i] = idx
            pr, pg, pb = pal[idx]
            er = (r - pr) / 8.0
            eg = (g - pg) / 8.0
            eb = (b - pb) / 8.0
            if x + 1 < width:
                j = i + 1
                rr[j] += er
                gg[j] += eg
                bb[j] += eb
            if not last_row:
                if x > 0:
                    j = next_base + x - 1
                    rr[j] += er
                    gg[j] += eg
                    bb[j] += eb
                j = next_base + x
                rr[j] += er * 2.0
                gg[j] += eg * 2.0
                bb[j] += eb * 2.0
                if x + 1 < width:
                    j = next_base + x + 1
                    rr[j] += er
                    gg[j] += eg
                    bb[j] += eb
    indices = np.asarray(flat_out, dtype=np.uint8).reshape(height, width)
    return Image.fromarray(_palette_rgb_table(palette)[indices], "RGB")


def floyd_steinberg_dither(
    image: Image.Image, palette: tuple[tuple[int, int, int], ...]
) -> Image.Image:
    """Pillow Floyd-Steinberg diffusion to exact palette RGB values."""
    return (
        image.convert("RGB")
        .quantize(palette=atlas_palette_image(palette), dither=Image.Dither.FLOYDSTEINBERG)
        .convert("RGB")
    )


def quantize_to_palette(
    image: Image.Image,
    palette: tuple[tuple[int, int, int], ...],
    *,
    dither: str = "atkinson",
    metric: str = "rgb",
) -> Image.Image:
    """Convert an RGB image to an image containing only exact palette colours."""
    method = normalize_dither(dither)
    if method == "none":
        return (
            image.convert("RGB")
            .quantize(palette=atlas_palette_image(palette), dither=Image.Dither.NONE)
            .convert("RGB")
        )
    if method == "floyd":
        return floyd_steinberg_dither(image, palette)
    return atkinson_dither(image, palette, metric=metric)


def calibrated_palette(
    device_palette: tuple[tuple[int, int, int], ...],
) -> tuple[tuple[int, int, int], ...] | None:
    """Return measured-appearance colours matching a known device palette order."""
    if set(device_palette) == set(SIX_COLOR_PALETTE):
        mapping = dict(zip(SIX_COLOR_PALETTE, E6_CALIBRATED_PALETTE, strict=True))
        return tuple(mapping[color] for color in device_palette)
    if set(device_palette) == set(SEVEN_COLOR_PALETTE):
        mapping = dict(zip(SEVEN_COLOR_PALETTE, ACEP_CALIBRATED_PALETTE, strict=True))
        return tuple(mapping[color] for color in device_palette)
    return None


def remap_palette_colors(
    image: Image.Image,
    source_palette: tuple[tuple[int, int, int], ...],
    device_palette: tuple[tuple[int, int, int], ...],
) -> Image.Image:
    """Map exact source-palette colours to the corresponding native device colours."""
    if source_palette == device_palette:
        return image
    arr = np.asarray(image.convert("RGB"), dtype=np.uint8)
    keys = (
        (arr[:, :, 0].astype(np.int32) << 16)
        | (arr[:, :, 1].astype(np.int32) << 8)
        | arr[:, :, 2].astype(np.int32)
    )
    out = np.zeros_like(arr)
    for source, device in zip(source_palette, device_palette, strict=True):
        source_key = (source[0] << 16) | (source[1] << 8) | source[2]
        mask = keys == source_key
        out[mask] = device
    return Image.fromarray(out, "RGB")


def quantize_to_device_palette(
    image: Image.Image,
    device_palette: tuple[tuple[int, int, int], ...],
    *,
    dither: str = "atkinson",
    metric: str = "rgb",
) -> Image.Image:
    """Dither against measured panel colours, then export native device colours."""
    calibrated = calibrated_palette(device_palette)
    target = calibrated or device_palette
    matching_metric = "rgb" if calibrated is not None else metric
    result = quantize_to_palette(image, target, dither=dither, metric=matching_metric)
    if calibrated is not None:
        result = remap_palette_colors(result, target, device_palette)
    return result
