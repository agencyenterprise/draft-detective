"""Show a PDF's pictures cropped the way its pages show them.

A PDF stores a cropped picture whole, with a clip that hides the rest, and
OpenDataLoader exports it whole. The hidden part may be something the author cut
out. Authors also place one chart twice, cropped to its legend and to its plot, so
the two line up as one figure; exported whole, the chart appears twice.

A cropped picture is replaced by a rendering of the area of the page it is seen in.
Pictures shown whole stay as they were exported; ones the page hides are removed.

Boxes are placed as the reader sees the page, after its rotation. OpenDataLoader
gives them that way, but PDFium gives them before it.
"""

import base64
import ctypes
import io
import math
import re
from typing import Any, NamedTuple

import pypdfium2 as pdfium  # type: ignore[import-untyped]
import pypdfium2.raw as pdfium_c  # type: ignore[import-untyped]
from pydantic import BaseModel
from xxhash import xxh128

_EMBEDDED_IMAGE_RE = re.compile(
    r"!\[(?P<alt>[^\]\n]*)\]\((?P<src>data:image/[\w.+-]+;base64,[A-Za-z0-9+/=]+)\)"
)

# All distances are in points, 72 to an inch.
# Two programs' figures for one picture's position differ by less than this.
_SAME_PLACE = 1.5
# Clips often shave a hairline off a picture's edge; that isn't a crop.
_MIN_CROP = 3.0
# Pieces of one picture this close together are read as one figure.
_MAX_PIECE_GAP = 6.0

# At least 144 dpi, so that text the page prints over a coarse picture is readable.
_MIN_PIXELS_PER_POINT = 2.0
# A rendering takes four bytes a pixel. Enough for a full page at 350 dpi.
_MAX_RENDER_PIXELS = 12_000_000


class Box(NamedTuple):
    left: float
    bottom: float
    right: float
    top: float

    def overlap(self, other: "Box") -> "Box":
        return Box(
            max(self.left, other.left),
            max(self.bottom, other.bottom),
            min(self.right, other.right),
            min(self.top, other.top),
        )

    def around(self, other: "Box") -> "Box":
        return Box(
            min(self.left, other.left),
            min(self.bottom, other.bottom),
            max(self.right, other.right),
            max(self.top, other.top),
        )

    @property
    def is_empty(self) -> bool:
        return self.left >= self.right or self.bottom >= self.top

    def turned(self, page: "Box", rotation: int) -> "Box":
        """This box once ``page`` is turned clockwise by ``rotation`` degrees."""
        left, bottom, right, top = self
        if rotation == 90:
            return Box(bottom, page.right - right, top, page.right - left)
        if rotation == 180:
            return Box(
                page.right - right, page.top - top, page.right - left, page.top - bottom
            )
        if rotation == 270:
            return Box(page.top - top, left, page.top - bottom, right)
        return self

    def is_near(self, other: "Box", distance: float) -> bool:
        gap = self.overlap(other)
        return gap.left - gap.right <= distance and gap.bottom - gap.top <= distance


class PicturePlace(BaseModel):
    """Where OpenDataLoader found a picture: its page, from 1, and its whole box."""

    page: int
    box: Box
    digest: str


class _Crop(BaseModel):
    """The part of a picture its page shows; an empty box if it shows none."""

    page: int
    visible: Box
    digest: str
    pixels_per_point: float


def picture_digest(src: str) -> str:
    return xxh128(src).hexdigest()


def crop_pictures(markdown: str, places: list[PicturePlace], file_path: str) -> str:
    """``markdown`` with its cropped pictures as the PDF's pages show them.

    ``places`` lists the PDF's pictures in the order of the markdown, which may
    have dropped some. The line count stays the same. The caller must hold the
    PDFium lock.
    """
    matches = list(_EMBEDDED_IMAGE_RE.finditer(markdown))
    if not matches:
        return markdown
    pdf = pdfium.PdfDocument(file_path)
    try:
        crops = _find_crops(pdf, [match["src"] for match in matches], places)
        pieces: list[str] = []
        cursor = 0
        for index, match in enumerate(matches):
            crop = crops[index]
            if crop is None:
                continue
            pieces.append(markdown[cursor : match.start()])
            cursor = match.end()
            if crop.visible.is_empty:
                continue
            previous = crops[index - 1] if index else None
            if previous is not None and _is_same_figure(previous, crop):
                continue  # Rendered with the piece before it.
            for later in crops[index + 1 :]:
                if later is None or not _is_same_figure(crop, later):
                    break
                crop.visible = crop.visible.around(later.visible)
                later.visible = crop.visible
            pieces.append(f"![{match['alt']}]({_render(pdf, crop)})")
        pieces.append(markdown[cursor:])
        return "".join(pieces)
    finally:
        pdf.close()


def _is_same_figure(one: _Crop, other: _Crop) -> bool:
    return (
        one.page == other.page
        and one.digest == other.digest
        and not one.visible.is_empty
        and not other.visible.is_empty
        and one.visible.is_near(other.visible, _MAX_PIECE_GAP)
    )


def _find_crops(
    pdf: Any, sources: list[str], places: list[PicturePlace]
) -> list[_Crop | None]:
    """The crop of each picture; None for one shown whole, or not found."""
    crops: list[_Crop | None] = []
    start = 0
    for source in sources:
        digest = picture_digest(source)
        found = next(
            (i for i in range(start, len(places)) if places[i].digest == digest), None
        )
        if found is None:
            crops.append(None)
            continue
        start = found + 1
        crops.append(_find_crop(pdf, places[found]))
    return crops


def _find_crop(pdf: Any, place: PicturePlace) -> _Crop | None:
    page = pdf[place.page - 1]
    try:
        rotation = page.get_rotation()
        unturned = Box(*page.get_bbox())
        for picture in page.get_objects(filter=[pdfium_c.FPDF_PAGEOBJ_IMAGE]):
            whole = Box(*picture.get_bounds()).turned(unturned, rotation)
            if any(abs(a - b) > _SAME_PLACE for a, b in zip(whole, place.box)):
                continue
            visible = whole.overlap(unturned.turned(unturned, rotation))
            for clip in _clip_boxes(picture):
                visible = visible.overlap(clip.turned(unturned, rotation))
            if all(abs(a - b) < _MIN_CROP for a, b in zip(whole, visible)):
                return None
            return _Crop(
                page=place.page,
                visible=visible,
                digest=place.digest,
                pixels_per_point=max(picture.get_px_size())
                / max(whole.right - whole.left, whole.top - whole.bottom),
            )
        return None
    finally:
        page.close()


def _clip_boxes(picture: Any) -> list[Box]:
    """The box around each path that clips ``picture``."""
    clip = pdfium_c.FPDFPageObj_GetClipPath(picture)
    boxes: list[Box] = []
    for path in range(pdfium_c.FPDFClipPath_CountPaths(clip)):
        xs: list[float] = []
        ys: list[float] = []
        for index in range(pdfium_c.FPDFClipPath_CountPathSegments(clip, path)):
            segment = pdfium_c.FPDFClipPath_GetPathSegment(clip, path, index)
            x, y = ctypes.c_float(), ctypes.c_float()
            if pdfium_c.FPDFPathSegment_GetPoint(segment, x, y):
                xs.append(x.value)
                ys.append(y.value)
        if xs:
            boxes.append(Box(min(xs), min(ys), max(xs), max(ys)))
    return boxes


def _render(pdf: Any, crop: _Crop) -> str:
    """The visible area of the page as a data URI, at the picture's resolution."""
    page = pdf[crop.page - 1]
    try:
        unturned = Box(*page.get_bbox())
        area, edges = crop.visible, unturned.turned(unturned, page.get_rotation())
        points = (area.right - area.left) * (area.top - area.bottom)
        scale = min(
            max(crop.pixels_per_point, _MIN_PIXELS_PER_POINT),
            math.sqrt(_MAX_RENDER_PIXELS / points),
        )
        # What to leave out on each side: left, bottom, right, top.
        margins = (
            area.left - edges.left,
            area.bottom - edges.bottom,
            edges.right - area.right,
            edges.top - area.top,
        )
        image = page.render(scale=scale, crop=margins, may_draw_forms=False).to_pil()
    finally:
        page.close()
    buffer = io.BytesIO()
    image.convert("RGB").save(buffer, format="PNG")
    return f"data:image/png;base64,{base64.b64encode(buffer.getvalue()).decode()}"
