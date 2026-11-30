"""The font of every image the server draws (task-644).

The Lambda base image ships no font, and the one built into Pillow has no
accented letter at all: "Café" came out as "Caf" followed by the missing-glyph
box. So the package carries its own, **Noto Sans** Regular and Bold (static TTF,
SIL Open Font License 1.1, ``media_summarizer/assets/fonts/OFL.txt``), about
0.9 MB: Latin (Vietnamese included), Greek and Cyrillic. ``COPY
media_summarizer/`` in the worker Dockerfile is what puts it in the image.

Every drawing takes its font from here, and asks :func:`covers` before setting
any text: a script Noto Sans does not cover -- Chinese, Japanese, Arabic, Hindi
-- is not drawn at all, because a cover is best-effort and a tile that keeps its
media-type glyph is better than one showing a row of boxes. Never a box.

Pillow is imported lazily, like everywhere else: only the worker image has it.
"""

from __future__ import annotations

import struct
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING, FrozenSet, Set

if TYPE_CHECKING:
    from PIL.ImageFont import FreeTypeFont

FONT_DIRECTORY = Path(__file__).resolve().parents[2] / "assets" / "fonts"
REGULAR_FONT_PATH = FONT_DIRECTORY / "NotoSans-Regular.ttf"
BOLD_FONT_PATH = FONT_DIRECTORY / "NotoSans-Bold.ttf"


def _path(bold: bool) -> Path:
    return BOLD_FONT_PATH if bold else REGULAR_FONT_PATH


@lru_cache(maxsize=32)
def font(size: int, *, bold: bool = False) -> "FreeTypeFont":
    """The embedded font at this pixel size. Raises ``ImportError`` without Pillow."""
    from PIL import ImageFont

    return ImageFont.truetype(str(_path(bold)), size=size)


def covers(text: str, *, bold: bool = False) -> bool:
    """Whether every character of ``text`` has a glyph in the embedded font."""
    covered = _covered_code_points(_path(bold))
    return all(ord(character) in covered for character in text)


# ---------------------------------------------------------------------------
# The font's character map, read from the file
# ---------------------------------------------------------------------------
# Pillow draws the missing-glyph box for an unmapped character and says nothing,
# so coverage is read from the TrueType `cmap` table itself: the Unicode subtables
# in format 4 (the Basic Multilingual Plane) and format 12 (all of Unicode). A
# character counts as covered when it maps to a glyph other than 0, `.notdef`.

_UNICODE_SUBTABLES = frozenset({(0, 3), (0, 4), (3, 1), (3, 10)})


@lru_cache(maxsize=2)
def _covered_code_points(path: Path) -> FrozenSet[int]:
    data = path.read_bytes()
    (table_count,) = struct.unpack_from(">H", data, 4)
    cmap_offset = None
    for index in range(table_count):
        tag, _checksum, offset, _length = struct.unpack_from(">4sIII", data, 12 + 16 * index)
        if tag == b"cmap":
            cmap_offset = offset
            break
    if cmap_offset is None:
        return frozenset()

    covered: Set[int] = set()
    (_version, subtable_count) = struct.unpack_from(">HH", data, cmap_offset)
    for index in range(subtable_count):
        platform, encoding, subtable_offset = struct.unpack_from(
            ">HHI", data, cmap_offset + 4 + 8 * index
        )
        if (platform, encoding) not in _UNICODE_SUBTABLES:
            continue
        start = cmap_offset + subtable_offset
        (subtable_format,) = struct.unpack_from(">H", data, start)
        if subtable_format == 4:
            covered |= _format_4(data, start)
        elif subtable_format == 12:
            covered |= _format_12(data, start)
    return frozenset(covered)


def _u16(data: bytes, offset: int) -> int:
    return struct.unpack_from(">H", data, offset)[0]


def _format_4(data: bytes, start: int) -> Set[int]:
    """Segment mapping to delta values."""
    segment_count = _u16(data, start + 6) // 2
    end_codes = start + 14
    start_codes = end_codes + 2 * segment_count + 2  # past `reservedPad`
    deltas = start_codes + 2 * segment_count
    range_offsets = deltas + 2 * segment_count

    covered: Set[int] = set()
    for segment in range(segment_count):
        last = _u16(data, end_codes + 2 * segment)
        first = _u16(data, start_codes + 2 * segment)
        delta = _u16(data, deltas + 2 * segment)
        range_offset_at = range_offsets + 2 * segment
        range_offset = _u16(data, range_offset_at)
        for code in range(first, last + 1):
            if code == 0xFFFF:
                continue
            if range_offset == 0:
                glyph = (code + delta) & 0xFFFF
            else:
                glyph = _u16(data, range_offset_at + range_offset + 2 * (code - first))
                if glyph:
                    glyph = (glyph + delta) & 0xFFFF
            if glyph:
                covered.add(code)
    return covered


def _format_12(data: bytes, start: int) -> Set[int]:
    """Segmented coverage."""
    (group_count,) = struct.unpack_from(">I", data, start + 12)
    covered: Set[int] = set()
    for group in range(group_count):
        first, last, first_glyph = struct.unpack_from(">III", data, start + 16 + 12 * group)
        for code in range(first, last + 1):
            if first_glyph + (code - first):
                covered.add(code)
    return covered
