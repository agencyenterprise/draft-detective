"""Make a large image small enough to send to a model.

A print-resolution figure can take megabytes, more than a model request may carry, while
the vision models scale a large image down before reading it anyway.
"""

import io
import logging

from PIL import Image, ImageOps

logger = logging.getLogger(__name__)

# The longest side to keep, tried in order until the result is small enough.
_LONGEST_SIDES = (2048, 1536, 1024)

# Shrinking decodes the whole image: this keeps a decompression bomb from taking the
# worker down with it, and leaves room for a 600 dpi letter-size scan (~34 MP).
_MAX_PIXELS = 40_000_000


def shrink_image(content: bytes, max_bytes: int) -> tuple[bytes, str] | None:
    """The image scaled down to at most ``max_bytes``, and its MIME type.

    PNG when that fits, since it keeps a chart's labels sharp, otherwise JPEG. An
    animation keeps its first frame. None when the image can't be read or made to fit.
    Synchronous and slow: call it on a worker thread.
    """

    try:
        with Image.open(io.BytesIO(content)) as image:
            if image.width * image.height > _MAX_PIXELS:
                logger.warning("Not shrinking %dx%d image", image.width, image.height)
                return None
            picture = _on_white(ImageOps.exif_transpose(image))
        for side in _LONGEST_SIDES:
            picture.thumbnail((side, side), Image.Resampling.LANCZOS)
            for image_format, mime_type in (
                ("PNG", "image/png"),
                ("JPEG", "image/jpeg"),
            ):
                buffer = io.BytesIO()
                picture.save(buffer, format=image_format, quality=90)
                if buffer.tell() <= max_bytes:
                    return buffer.getvalue(), mime_type
    except Exception:
        logger.warning("Could not shrink image", exc_info=True)
    return None


def _on_white(image: Image.Image) -> Image.Image:
    """The image in RGB, its transparent parts white, as on the page."""

    if not image.has_transparency_data:
        return image.convert("RGB")
    layer = image.convert("RGBA")
    page = Image.new("RGBA", layer.size, "white")
    return Image.alpha_composite(page, layer).convert("RGB")
