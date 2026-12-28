"""Inspect Waveshare e-Paper driver source to infer panel colour capabilities.

Uploader conversion adapts automatically to whichever driver is configured in
``config.ini`` (or selected by the installer), including custom drivers: palette
drivers declare their palette in ``getbuffer()`` (``putpalette``), B/W drivers convert
to mode ``1``, and two-buffer drivers expose ``display(black, red/yellow)``.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass
from pathlib import Path

from .epaper import SEVEN_COLOR_PALETTE, SIX_COLOR_PALETTE

BLACK = (0, 0, 0)
WHITE = (255, 255, 255)
RED = (255, 0, 0)
BWR_PALETTE = (BLACK, WHITE, RED)

# Fallbacks for bundled panels when driver source is not on sys.path (local tests).
KNOWN_PALETTES: dict[str, tuple[tuple[int, int, int], ...]] = {
    "epd7in3e": SIX_COLOR_PALETTE,
    "epd5in65f": SEVEN_COLOR_PALETTE,
    "epd7in3f": SEVEN_COLOR_PALETTE,
    "epd4in01f": SEVEN_COLOR_PALETTE,
}
KNOWN_MONO_DRIVERS: frozenset[str] = frozenset({"epd7in5_V2", "epd2in13_V3"})
KNOWN_BWR_DRIVERS: frozenset[str] = frozenset({"epd7in5b_V2"})


@dataclass(frozen=True)
class PanelCapabilities:
    """Detected colour capabilities of a Waveshare driver module."""

    palette: tuple[tuple[int, int, int], ...] | None = None
    two_plane: bool = False
    monochrome: bool = False
    supports_gray4: bool = False


def _driver_source(driver: str) -> Path | None:
    import sys

    for entry in sys.path:
        candidate = Path(entry or ".") / "waveshare_epd" / f"{driver}.py"
        if candidate.is_file():
            return candidate
    return None


def _flatten_ints(node: ast.AST, constants: dict[str, ast.AST] | None = None) -> list[int] | None:
    """Evaluate simple integer tuples/lists/arithmetic used in putpalette calls."""
    if isinstance(node, ast.Constant) and isinstance(node.value, int):
        return [node.value]
    if isinstance(node, (ast.Tuple, ast.List)):
        values: list[int] = []
        for item in node.elts:
            part = _flatten_ints(item, constants)
            if part is None:
                return None
            values.extend(part)
        return values
    if isinstance(node, ast.BinOp):
        left = _flatten_ints(node.left, constants)
        right = _flatten_ints(node.right, constants)
        if left is None or right is None:
            return None
        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Mult) and (len(left) == 1 or len(right) == 1):
            single, seq = (right, left) if len(left) == 1 else (left, right)
            return seq * max(0, single[0])
        return None
    if isinstance(node, ast.Name) and constants and node.id in constants:
        return _flatten_ints(constants[node.id], constants)
    return None


def _palette_from_node(node: ast.AST, constants: dict[str, ast.AST] | None = None):
    # Most Waveshare drivers write `(colours...) + (0,0,0)*249`; use the colour part.
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left = _flatten_ints(node.left, constants)
        if left is not None and len(left) >= 6 and len(left) % 3 == 0 and len(left) <= 48:
            values = left
        else:
            values = _flatten_ints(node, constants)
    else:
        values = _flatten_ints(node, constants)
    if not values or len(values) < 6:
        return None
    colours: list[tuple[int, int, int]] = []
    values = values[: (len(values) // 3) * 3]
    for index in range(0, len(values), 3):
        rgb = (int(values[index]), int(values[index + 1]), int(values[index + 2]))
        if not all(0 <= channel <= 255 for channel in rgb):
            continue
        if rgb not in colours:
            colours.append(rgb)
        if len(colours) >= 64:
            break
    return tuple(colours) if len(colours) >= 2 else None


def _inspect_source(source: str) -> PanelCapabilities:
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return PanelCapabilities()
    module_constants: dict[str, ast.AST] = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    module_constants[target.id] = node.value
    palette = None
    mono = False
    two_plane = False
    gray4 = False
    for node in tree.body:
        if not (isinstance(node, ast.ClassDef) and node.name == "EPD"):
            continue
        for member in node.body:
            if not isinstance(member, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            if member.name.startswith("getbuffer_4Gray") or member.name.startswith("display_4Gray"):
                gray4 = True
            if member.name == "display":
                two_plane = len(member.args.args) >= 3
            if member.name in ("getbuffer_4Gray", "display_4Gray", "Init_4Gray", "init_4Gray"):
                gray4 = True
            if member.name != "getbuffer":
                continue
            local_constants = dict(module_constants)
            for sub in ast.walk(member):
                if isinstance(sub, ast.Assign):
                    for target in sub.targets:
                        if isinstance(target, ast.Name):
                            local_constants[target.id] = sub.value
            for sub in ast.walk(member):
                if not isinstance(sub, ast.Call):
                    continue
                func = sub.func
                if isinstance(func, ast.Attribute) and func.attr == "putpalette" and sub.args:
                    parsed = _palette_from_node(sub.args[0], local_constants)
                    if parsed:
                        palette = parsed
                if (
                    isinstance(func, ast.Attribute)
                    and func.attr == "convert"
                    and sub.args
                    and isinstance(sub.args[0], ast.Constant)
                    and str(sub.args[0].value) == "1"
                ):
                    mono = True
    return PanelCapabilities(
        palette=palette,
        two_plane=two_plane,
        monochrome=mono,
        supports_gray4=gray4,
    )


def inspect_driver(driver: str) -> PanelCapabilities:
    """Inspect a configured Waveshare driver and return its panel capabilities."""
    source = _driver_source(driver)
    if source is not None:
        try:
            caps = _inspect_source(source.read_text(encoding="utf-8", errors="ignore"))
        except OSError:
            caps = PanelCapabilities()
        # Source-driven detection is authoritative; fall back to warned-known panels
        # only when a property could not be parsed from the source.
        if caps.palette is None:
            caps = PanelCapabilities(
                palette=KNOWN_PALETTES.get(driver),
                two_plane=caps.two_plane or driver in KNOWN_BWR_DRIVERS,
                monochrome=caps.monochrome or driver in KNOWN_MONO_DRIVERS,
                supports_gray4=caps.supports_gray4,
            )
        return caps
    return PanelCapabilities(
        palette=KNOWN_PALETTES.get(driver),
        two_plane=driver in KNOWN_BWR_DRIVERS,
        monochrome=driver in KNOWN_MONO_DRIVERS,
        supports_gray4=driver in KNOWN_MONO_DRIVERS,
    )
