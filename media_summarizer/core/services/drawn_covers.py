"""Covers the server draws for a finished media that has no image (task-645).

Every audio, every shared note and a third of the articles used to show the same
grey type glyph on a grey tile. The owner's direction is "the content as the
picture": the tile shows what the media is made of. Same mechanism as a document
(task-343, task-344) -- the server draws a 16:9 image, ``cover_capture`` frames
and stores it at ``covers/{media_item_id}.jpg`` -- so the apps change nothing and
every screen that shows a cover gets it.

Three drawings, from what the pipeline already holds:

- **article page** (``media_type`` ``article``): white paper, wide margins; the
  site in small grey capitals, a hairline rule, the title in bold on three lines
  at most, then the opening of the extracted text in grey down to the bottom
  edge, cut with an ellipsis. Not a screenshot of the web page: the render worker
  reads only some pages, loads neither images nor fonts, and a press site seen
  from eu-west-3 would show its cookie wall.
- **note page** (``shared_text``, and an imported ``.txt``/``.md``/``.rtf``
  document): the first lines of the text in ink on cream paper, no title, so it
  never reads as an article.
- **sound card** (``audio``, ``audio_file``): about 26 bars, taller in the middle,
  on the light audio container colour. Decorative, not measured: the bar heights
  come from a draw seeded by the media item id, so one media always gets the same
  card. The duration is the real one Deepgram measured, written ``m:ss`` bottom
  right; without one, only the bars.

Rules, all of them inherited from ``cover_capture``'s contract:

- **Only where there is no image.** A media whose job or any save already carries
  one keeps it; the job's cover is set under a condition that it has none, which
  also makes a redelivered completion event a no-op.
- **Only a delivered media.** Called from the success branch of the completion
  consumer and nowhere else. Podcasts, videos and image posts are out of scope.
- **No drawing rather than a box.** Text is set in the embedded Noto Sans
  (``drawing_font``); any drawn string holding a character the font lacks cancels
  the whole drawing, and the tile keeps its glyph.
- **Never fails anything.** Every failure -- reading the text, drawing, storing,
  writing the job -- is logged and returns ``None``; the import is already done and
  the completion event must not be replayed for a picture.
"""

from __future__ import annotations

import hashlib
import logging
import math
import random
import re
from dataclasses import dataclass
from enum import Enum
from io import BytesIO
from typing import TYPE_CHECKING, Any, List, Optional, Sequence, Tuple
from urllib.parse import urlsplit

from media_summarizer.core.models.user_media import StoredFile, StoredFileKind, UserMediaRecord
from media_summarizer.core.services import cover_capture, drawing_font
from media_summarizer.utils.logging_config import log_event

if TYPE_CHECKING:
    from PIL.ImageDraw import ImageDraw
    from PIL.ImageFont import FreeTypeFont

logger = logging.getLogger(__name__)

EVENT_DRAWN = "media_cover.drawn"
EVENT_SKIPPED = "media_cover.drawing_skipped"
EVENT_FAILED = "media_cover.drawing_failed"

# The canvas is already the tile's 16:9, at twice the stored 640x360 so the
# downscale in `cover_capture` sharpens it.
CANVAS_WIDTH = 1280
CANVAS_HEIGHT = 720

#: The opening of a text is all a page shows; never the whole transcript.
TEXT_READ_BYTES = 8 * 1024

# The app's light palette (mobile/src/constants/theme.ts), frozen into the image.
_PAPER_WHITE = (255, 255, 255)  # surface
_PAPER_CREAM = (255, 248, 217)  # #fff8d9
_INK = (43, 45, 66)  # textMain #2b2d42
_INK_SUBTLE = (92, 104, 128)  # textSubtle #5c6880
_RULE = (200, 199, 189)  # outlineVariant #c8c7bd
_AUDIO_LIGHT = (212, 233, 210)  # audioContainer #d4e9d2
_AUDIO_DARK = (39, 80, 41)  # audioContainer, dark theme #275029

_ELLIPSIS = "…"


class DrawnCoverKind(str, Enum):
    """Which drawing a media gets. Stable: logged as the cover's ``source``."""

    ARTICLE_PAGE = "article_page"
    NOTE_PAGE = "note_page"
    SOUND_CARD = "sound_card"


def drawn_cover_kind(
    media_type: Optional[str], stored_files: Sequence[StoredFile] = ()
) -> Optional[DrawnCoverKind]:
    """The drawing this media gets, or ``None`` when it gets none."""
    if media_type == "article":
        return DrawnCoverKind.ARTICLE_PAGE
    if media_type == "shared_text":
        return DrawnCoverKind.NOTE_PAGE
    if media_type == "document" and stored_files and stored_files[0].kind is StoredFileKind.TEXT:
        # A .txt, .md or .rtf import: the only documents with no page to render.
        return DrawnCoverKind.NOTE_PAGE
    if media_type in ("audio", "audio_file"):
        return DrawnCoverKind.SOUND_CARD
    return None


# ---------------------------------------------------------------------------
# Text
# ---------------------------------------------------------------------------

_MD_IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_MD_LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")
_MD_LINE_MARK = re.compile(r"^\s{0,3}(#{1,6}\s+|>\s?)")
_MD_EMPHASIS = re.compile(r"\*\*|__|`")


def _clean_line(raw: str) -> str:
    """One line as a reader sees it: Markdown marks gone, spaces collapsed."""
    line = _MD_IMAGE.sub("", raw)
    line = _MD_LINK.sub(r"\1", line)
    line = _MD_LINE_MARK.sub("", line)
    line = _MD_EMPHASIS.sub("", line)
    return " ".join(line.split())


def _blocks(text: str) -> List[str]:
    """The text's lines as blocks, in order; a run of blank lines is one gap.

    Every line is its own block: extracted articles put one paragraph per line,
    and some separate them by a single newline only, so joining lines would merge
    a whole page -- title, date and body -- into one block. A note keeps its lines
    as written, so a list stays a list. A blank line between two lines is an empty
    block, which ``_flow`` turns into a gap; an article drops those.
    """
    blocks: List[str] = []
    for raw in text.splitlines():
        line = _clean_line(raw)
        if line:
            blocks.append(line)
        elif blocks and blocks[-1]:
            blocks.append("")
    return blocks


# A figure or table caption the extractor kept as a paragraph, sometimes glued to
# the alt text of its icon: "Figure 1 - ...", "graphiqueFigure 1 - ...",
# "Tableau 2 : ...". Short, so prose that cites a figure is never taken for one.
_CAPTION = re.compile(
    r"^(?:graphique|tableau|carte|image|illustration|chart|table|figure)?\s*"
    r"(?:figure|fig\.|graphique|graph|tableau|table|carte|chart)\s*\d+\b",
    re.IGNORECASE,
)
_CAPTION_MAX_LENGTH = 200
_TITLE_TRAILING = " ,;:.…-–—"
_TITLE_SEPARATORS = " ,;:.…-–—|"


def _without_title(paragraph: str, title: str) -> str:
    """The paragraph without the title it opens with; unchanged when it does not.

    A post's title is its first sentence cut on a word (``title_derivation``),
    so the text repeats it and goes on; a page's text often opens on its title
    alone. Either way the page shows the title once, in bold.
    """
    head = title.rstrip(_TITLE_TRAILING)
    if not head or paragraph[: len(head)].casefold() != head.casefold():
        return paragraph
    rest = paragraph[len(head) :]
    if rest[:1].isalnum():
        # "Empreinte carbone" does not open "Empreinte carbonée".
        return paragraph
    return rest.lstrip(_TITLE_SEPARATORS)


def _article_body(text: str, title: Optional[str]) -> List[str]:
    """The paragraphs to show under the title.

    The extracted text usually opens on the title itself, and often on a few
    fragments -- dates, captions, "Previous entities:" -- before the first real
    paragraph; the page starts at the first paragraph that reads like prose when
    there is one early enough. Figure and table captions are never shown.
    """
    paragraphs = [block for block in _blocks(text) if block]
    if paragraphs and title:
        opening = _without_title(paragraphs[0], title)
        paragraphs = ([opening] if opening else []) + paragraphs[1:]
    paragraphs = [paragraph for paragraph in paragraphs if len(paragraph) > _CAPTION_MAX_LENGTH or not _CAPTION.match(paragraph)]
    for index, paragraph in enumerate(paragraphs[:8]):
        if len(paragraph) >= 80:
            return paragraphs[index:]
    return paragraphs


def _site_name(job: Any) -> Optional[str]:
    """The publisher the extractor resolved, or the host of the address."""
    name = " ".join(str(getattr(job, "creator_name", None) or "").split())
    if name:
        return name
    host = urlsplit(str(getattr(job, "source_url", None) or "")).hostname or ""
    return host.removeprefix("www.") or None


def format_duration(seconds: float) -> str:
    """``m:ss``, minutes unbounded: 75 min reads ``75:00``."""
    total = int(round(seconds))
    return f"{total // 60}:{total % 60:02d}"


# ---------------------------------------------------------------------------
# Layout
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _Text:
    x: float
    y: float
    text: str
    size: int
    bold: bool
    fill: Tuple[int, int, int]
    anchor: str = "la"
    tracking: float = 0.0


def _wrap(draw: "ImageDraw", text: str, font: "FreeTypeFont", width: float) -> List[str]:
    """Greedy word wrap; a word longer than the line is broken where it overflows."""
    lines: List[str] = []
    current = ""
    for word in text.split(" "):
        candidate = f"{current} {word}" if current else word
        if draw.textlength(candidate, font=font) <= width:
            current = candidate
            continue
        if current:
            lines.append(current)
        while draw.textlength(word, font=font) > width and len(word) > 1:
            cut = len(word) - 1
            while cut > 1 and draw.textlength(word[:cut], font=font) > width:
                cut -= 1
            lines.append(word[:cut])
            word = word[cut:]
        current = word
    if current:
        lines.append(current)
    return lines


def _ellipsized(draw: "ImageDraw", line: str, font: "FreeTypeFont", width: float) -> str:
    """The line with an ellipsis that still fits: the text goes on beyond it."""
    base = line.rstrip(" .,;:")
    while base and draw.textlength(base + _ELLIPSIS, font=font) > width:
        base = base[:-1].rstrip(" .,;:")
    return base + _ELLIPSIS


def _flow(
    draw: "ImageDraw",
    blocks: Sequence[str],
    *,
    x: float,
    top: float,
    bottom: float,
    width: float,
    size: int,
    line_height: float,
    block_gap: float,
    fill: Tuple[int, int, int],
    bold: bool = False,
    max_lines: Optional[int] = None,
) -> Tuple[List[_Text], float]:
    """Lay blocks out line by line until ``bottom`` (or ``max_lines``).

    Returns the lines and the y under the last one. When text is left over, the
    last line placed ends with an ellipsis.
    """
    font = drawing_font.font(size, bold=bold)
    placed: List[_Text] = []
    y = top
    truncated = False
    for block_index, block in enumerate(blocks):
        if not block:
            y += line_height / 2
            continue
        if block_index and placed:
            y += block_gap
        for line in _wrap(draw, block, font, width):
            full = (max_lines is not None and len(placed) >= max_lines) or y + line_height > bottom
            if full:
                truncated = True
                break
            placed.append(_Text(x, y, line, size, bold, fill))
            y += line_height
        if truncated:
            break
    if truncated and placed:
        last = placed[-1]
        placed[-1] = _Text(
            last.x, last.y, _ellipsized(draw, last.text, font, width), size, bold, fill
        )
    return placed, y


def _paint(image: Any, texts: Sequence[_Text]) -> None:
    from PIL import ImageDraw

    draw = ImageDraw.Draw(image)
    for item in texts:
        font = drawing_font.font(item.size, bold=item.bold)
        if not item.tracking:
            draw.text((item.x, item.y), item.text, font=font, fill=item.fill, anchor=item.anchor)
            continue
        x = item.x
        for character in item.text:
            draw.text((x, item.y), character, font=font, fill=item.fill, anchor=item.anchor)
            x += draw.textlength(character, font=font) + item.tracking


def _covered(texts: Sequence[_Text]) -> bool:
    return all(drawing_font.covers(item.text, bold=item.bold) for item in texts)


def _png(image: Any) -> bytes:
    buffer = BytesIO()
    image.save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()


# ---------------------------------------------------------------------------
# The three drawings. Each returns PNG bytes, or None when it draws nothing.
# Pillow is imported inside: only the worker image has it.
# ---------------------------------------------------------------------------

_MARGIN_X = 112
_TEXT_WIDTH = CANVAS_WIDTH - 2 * _MARGIN_X


def render_article_page(*, site: Optional[str], title: Optional[str], text: str) -> Optional[bytes]:
    from PIL import Image, ImageDraw

    title = " ".join((title or "").split()) or None
    body = _article_body(text, title)
    if not title and not body:
        return None

    image = Image.new("RGB", (CANVAS_WIDTH, CANVAS_HEIGHT), _PAPER_WHITE)
    draw = ImageDraw.Draw(image)
    texts: List[_Text] = []
    y: float = 76
    if site:
        site_font = drawing_font.font(24)
        label = site.upper()
        # The tracking widens the line by 3 px a character.
        if draw.textlength(label, font=site_font) + 3 * len(label) > _TEXT_WIDTH:
            label = _ellipsized(draw, label, site_font, _TEXT_WIDTH - 3 * len(label))
        texts.append(_Text(_MARGIN_X, y, label, 24, False, _INK_SUBTLE, tracking=3.0))
        y += 46
        draw.line([(_MARGIN_X, y), (CANVAS_WIDTH - _MARGIN_X, y)], fill=_RULE, width=2)
        y += 32
    if title:
        lines, y = _flow(
            draw, [title], x=_MARGIN_X, top=y, bottom=CANVAS_HEIGHT - 40, width=_TEXT_WIDTH,
            size=50, line_height=62, block_gap=0, fill=_INK, bold=True, max_lines=3,
        )
        texts.extend(lines)
        y += 22
    if body:
        lines, _ = _flow(
            draw, body, x=_MARGIN_X, top=y, bottom=CANVAS_HEIGHT - 36, width=_TEXT_WIDTH,
            size=30, line_height=44, block_gap=14, fill=_INK_SUBTLE,
        )
        texts.extend(lines)

    if not _covered(texts):
        return None
    _paint(image, texts)
    return _png(image)


def render_note_page(*, text: str) -> Optional[bytes]:
    from PIL import Image, ImageDraw

    blocks = _blocks(text)
    if not any(blocks):
        return None
    image = Image.new("RGB", (CANVAS_WIDTH, CANVAS_HEIGHT), _PAPER_CREAM)
    draw = ImageDraw.Draw(image)
    texts, _ = _flow(
        draw, blocks, x=96, top=80, bottom=CANVAS_HEIGHT - 48, width=CANVAS_WIDTH - 2 * 96,
        size=40, line_height=58, block_gap=4, fill=_INK,
    )
    if not texts or not _covered(texts):
        return None
    _paint(image, texts)
    return _png(image)


_BAR_COUNT = 26


def _bar_heights(seed: str, *, count: int, tallest: float, shortest: float) -> List[float]:
    """Decorative heights: higher in the middle, drawn from a seed, so stable."""
    rng = random.Random(int.from_bytes(hashlib.sha256(seed.encode("utf-8")).digest()[:8], "big"))
    heights = []
    for index in range(count):
        envelope = 0.3 + 0.7 * math.sin(math.pi * (index + 0.5) / count)
        heights.append(max(shortest, tallest * envelope * (0.5 + 0.5 * rng.random())))
    return heights


def render_sound_card(*, seed: str, duration_seconds: Optional[float]) -> Optional[bytes]:
    from PIL import Image, ImageDraw

    image = Image.new("RGB", (CANVAS_WIDTH, CANVAS_HEIGHT), _AUDIO_LIGHT)
    draw = ImageDraw.Draw(image)
    left, right = 150.0, CANVAS_WIDTH - 150.0
    step = (right - left) / _BAR_COUNT
    bar_width = step * 0.56
    centre = CANVAS_HEIGHT * 0.45
    for index, height in enumerate(
        _bar_heights(seed, count=_BAR_COUNT, tallest=400, shortest=36)
    ):
        x = left + index * step + (step - bar_width) / 2
        draw.rounded_rectangle(
            [(x, centre - height / 2), (x + bar_width, centre + height / 2)],
            radius=bar_width / 2,
            fill=_AUDIO_DARK,
        )

    texts: List[_Text] = []
    if duration_seconds and duration_seconds > 0:
        texts.append(
            _Text(
                CANVAS_WIDTH - 96, CANVAS_HEIGHT - 60, format_duration(duration_seconds),
                64, True, _AUDIO_DARK, anchor="rs",
            )
        )
    if not _covered(texts):
        return None
    _paint(image, texts)
    return _png(image)


# ---------------------------------------------------------------------------
# Attaching it
# ---------------------------------------------------------------------------


async def _opening_text(transcription_s3_key: Optional[str]) -> str:
    if not transcription_s3_key:
        return ""
    from media_summarizer.utils import s3
    from media_summarizer.utils.env import required_env

    raw = await s3.read_object_prefix(
        required_env("TRANSCRIPT_BUCKET"), transcription_s3_key, TEXT_READ_BYTES
    )
    # A cut in the middle of a multi-byte character loses that character only.
    return raw.decode("utf-8", errors="ignore")


async def _render(
    kind: DrawnCoverKind,
    *,
    job: Any,
    own: Optional[UserMediaRecord],
    transcription_s3_key: Optional[str],
) -> Optional[bytes]:
    if kind is DrawnCoverKind.SOUND_CARD:
        from media_summarizer.core.services.durable_media_service import media_duration_seconds

        duration = media_duration_seconds(job) or (own.duration_seconds if own else None)
        return render_sound_card(seed=str(job.media_item_id), duration_seconds=duration)
    text = await _opening_text(transcription_s3_key or getattr(job, "transcription_s3_key", None))
    if kind is DrawnCoverKind.NOTE_PAGE:
        return render_note_page(text=text)
    title = getattr(job, "title", None) or (own.title if own else None)
    return render_article_page(site=_site_name(job), title=title, text=text)


async def attach_drawn_cover(
    *,
    job: Any,
    saves: Sequence[UserMediaRecord],
    transcription_s3_key: Optional[str],
) -> Optional[str]:
    """Draw and attach the cover of a delivered media that has none. Never raises.

    ``job`` is the content job of the completion event and ``saves`` every save of
    its content. Returns the stored locator, or ``None`` when nothing was drawn.
    """
    media_item_id = getattr(job, "media_item_id", None)
    try:
        if job is None or not media_item_id or getattr(job, "media_image", None):
            return None
        if any(row.thumbnail_url for row in saves):
            return None
        own = next((row for row in saves if row.media_item_id == media_item_id), None)
        kind = drawn_cover_kind(
            getattr(job, "media_type", None), own.stored_files if own else ()
        )
        if kind is None:
            return None

        png = await _render(kind, job=job, own=own, transcription_s3_key=transcription_s3_key)
        if not png:
            log_event(
                logger,
                logging.INFO,
                EVENT_SKIPPED,
                "Nothing to draw, or text outside the embedded font; the tile keeps its glyph",
                media_item_id=media_item_id,
                source=kind.value,
            )
            return None

        locator = await cover_capture.capture_document_page(
            page_image=png, media_item_id=media_item_id, source=kind.value
        )
        if not locator:
            return None

        from media_summarizer.core.services.durable_media_service import mirror_attributes
        from media_summarizer.utils import database_async

        if not await database_async.set_processing_job_media_image_if_absent(job.id, locator):
            # An image arrived meanwhile, or a previous delivery already attached
            # this one: either way the job's cover is not ours to set.
            return None
        for row in saves:
            if not row.thumbnail_url:
                await mirror_attributes(
                    user_id=row.user_id,
                    media_item_id=row.media_item_id,
                    attributes={"thumbnail_url": locator},
                )
        log_event(
            logger,
            logging.INFO,
            EVENT_DRAWN,
            "Drawn cover attached to a media without an image",
            media_item_id=media_item_id,
            source=kind.value,
            saves=len(saves),
        )
        return locator
    except Exception as exc:  # noqa: BLE001 - a cover never fails an import
        log_event(
            logger,
            logging.WARNING,
            EVENT_FAILED,
            "Drawn cover could not be attached; the tile keeps its glyph",
            media_item_id=media_item_id,
            error_type=type(exc).__name__,
            exc_info=exc,
        )
        return None
