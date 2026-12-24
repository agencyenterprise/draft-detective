"""Clean up the pictures embedded in converted PDF markdown.

A PDF stores bullets, rules, box backgrounds and shadows as pictures too: one
report had 218, of which 4 were worth keeping. Each one kept becomes a file and
a reference the agents read.

Some figures have a transparent background, which the page prints on white. Left
transparent, black labels vanish wherever they are shown on black.
"""

import base64
import io
import logging
import re

from PIL import Image, ImageStat

logger = logging.getLogger(__name__)

_EMBEDDED_IMAGE_RE = re.compile(
    r"!\[[^\]\n]*\]\(data:image/[\w.+-]+;base64,(?P<data>[A-Za-z0-9+/=]+)\)"
)

# Figures are larger than this on their short side; bullets and rules aren't.
_MIN_SIDE_PX = 100

# Not decoded above this size, and kept: it holds a page-sized scan at 600 dpi.
_MAX_DECODED_PIXELS = 40_000_000

# How far apart the lowest and highest value (0 to 255) of a picture's red, green
# or blue must be, as printed on white. In the reports measured, box shadows reach 102 and the palest
# photo 124.
_MIN_CONTRAST = 112


def drop_decorative_images(markdown: str) -> str:
    """``markdown`` without its tiny or blank embedded pictures.

    The line count stays the same: a picture alone on its line leaves it empty.
    """
    return _EMBEDDED_IMAGE_RE.sub(
        lambda match: "" if _is_decorative(match["data"]) else match[0], markdown
    )


def flatten_on_white(markdown: str) -> str:
    """``markdown`` with its transparent pictures on white, as a page prints them."""
    return _EMBEDDED_IMAGE_RE.sub(
        lambda match: match[0].replace(match["data"], _on_white(match["data"])),
        markdown,
    )


def _on_white(data: str) -> str:
    try:
        with Image.open(io.BytesIO(base64.b64decode(data))) as image:
            if (
                not image.has_transparency_data
                or image.width * image.height > _MAX_DECODED_PIXELS
            ):
                return data
            buffer = io.BytesIO()
            _printed(image).save(buffer, format="PNG")
            return base64.b64encode(buffer.getvalue()).decode()
    except Exception:
        logger.warning("Could not flatten a picture from a PDF", exc_info=True)
        return data


def _printed(image: Image.Image) -> Image.Image:
    """``image`` in RGB, on white where it is transparent."""
    if not image.has_transparency_data:
        return image.convert("RGB")
    layer = image.convert("RGBA")
    flat = Image.new("RGB", layer.size, "white")
    flat.paste(layer, mask=layer.getchannel("A"))
    return flat


def _is_decorative(data: str) -> bool:
    try:
        with Image.open(io.BytesIO(base64.b64decode(data))) as image:
            if min(image.size) < _MIN_SIDE_PX:
                return True
            if image.width * image.height > _MAX_DECODED_PIXELS:
                return False
            channels = ImageStat.Stat(_printed(image)).extrema
            return max(high - low for low, high in channels) < _MIN_CONTRAST
    except Exception:
        logger.warning("Could not read a picture embedded in a PDF", exc_info=True)
        return False
