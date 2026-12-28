"""Make a large image small enough to send to a model.

A print-resolution figure can take megabytes, more than a model request may carry, while
the vision models scale a large image down before reading it anyway.
"""

import asyncio
import fcntl
import io
import logging
import tempfile
from pathlib import Path

from PIL import Image, ImageCms, ImageOps

logger = logging.getLogger(__name__)

# The longest side to keep, tried in order until the result is small enough.
_LONGEST_SIDES = (2048, 1536, 1024)

# The most memory the pixels of one image may take while it is scaled down; with the
# encoding, a worker grows by up to about 270 MB. Enough for a 600 dpi letter-size scan
# in colour (~34 MP, 135 MB). A JPEG counts at the reduced size it is decoded at, so a
# camera photo passes.
_MAX_DECODED_BYTES = 200_000_000

# One image at a time. The API's worker processes share one container's memory, and
# idle they take most of it, so the turn is shared too: the semaphore queues the images
# of this process, holding none of the threads the rest of the server uses, and the lock
# on this file queues the processes. The system drops the lock if its process dies.
_SHRINK_SLOT = asyncio.Semaphore(1)
_LOCK_PATH = Path(tempfile.gettempdir()) / "draft-detective-shrink-image.lock"


async def shrink_image_in_turn(
    content: bytes, max_bytes: int
) -> tuple[bytes, str] | None:
    """``shrink_image`` off the event loop, after the images already waiting."""

    async with _SHRINK_SLOT:
        return await asyncio.to_thread(_shrink_holding_the_lock, content, max_bytes)


def _shrink_holding_the_lock(
    content: bytes, max_bytes: int
) -> tuple[bytes, str] | None:
    with _LOCK_PATH.open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        return shrink_image(content, max_bytes)


def shrink_image(content: bytes, max_bytes: int) -> tuple[bytes, str] | None:
    """The image scaled down to at most ``max_bytes``, and its MIME type.

    PNG when that fits, since it keeps a chart's labels sharp, otherwise JPEG. An
    animation keeps its first frame. None when the image can't be read or made to fit.
    Synchronous and slow: a server calls ``shrink_image_in_turn``.
    """

    try:
        picture = _scaled_down(content)
        return _encoded_within(picture, max_bytes) if picture else None
    except Exception:
        logger.warning("Could not shrink image", exc_info=True)
        return None


def _scaled_down(content: bytes) -> Image.Image | None:
    """The image at the largest size kept, as a reader sees it: upright, in sRGB, on white.

    Scaled down before anything else, so only the scaling holds full-size copies.
    """

    side = _LONGEST_SIDES[0]
    with Image.open(io.BytesIO(content)) as image:
        # Lets a JPEG be decoded at a half, a quarter or an eighth of its size, no smaller
        # than what is asked for; does nothing to the rest. Asked for in the image's own
        # proportions: the short side of a square would keep a wide photo at full size.
        scale = side / max(image.size)
        image.draft(None, (int(image.width * scale), int(image.height * scale)))
        if _decoded_bytes(image) > _MAX_DECODED_BYTES:
            logger.warning("Not shrinking %dx%d image", image.width, image.height)
            return None
        scaled: Image.Image = image
        if image.mode in ("1", "P"):
            # Pillow scales these without smoothing, which garbles a chart's labels.
            scaled = image.convert("RGBA" if image.has_transparency_data else "RGB")
        scaled.thumbnail((side, side), Image.Resampling.LANCZOS)
        if scaled.mode.startswith("I"):
            scaled = _in_8_bits(scaled)
        return _in_srgb(_on_white(ImageOps.exif_transpose(scaled)))


def _decoded_bytes(image: Image.Image) -> int:
    """What scaling the image down holds at its peak: Pillow's pixels, and any copy."""

    if image.mode in ("1", "P"):
        per_pixel = 9 if image.has_transparency_data else 5
    else:
        # What isn't listed has transparency, and is copied once to scale it.
        per_pixel = {"L": 1, "I;16": 2, "RGB": 4, "CMYK": 4}.get(image.mode, 8)
    return image.width * image.height * per_pixel


def _encoded_within(picture: Image.Image, max_bytes: int) -> tuple[bytes, str] | None:
    for side in _LONGEST_SIDES:
        picture.thumbnail((side, side), Image.Resampling.LANCZOS)
        for image_format, mime_type in (("PNG", "image/png"), ("JPEG", "image/jpeg")):
            buffer = io.BytesIO()
            picture.save(buffer, format=image_format, quality=90)
            if buffer.tell() <= max_bytes:
                return buffer.getvalue(), mime_type
    return None


def _in_8_bits(image: Image.Image) -> Image.Image:
    """A 16-bit grayscale image in 8 bits, which Pillow would otherwise clip to white."""

    wide = image.convert("I")
    # A transparent grey level is given in 16 bits, and would match the wrong one.
    wide.info.pop("transparency", None)
    return wide.point(lambda value: value * (1 / 256)).convert("L")


def _on_white(image: Image.Image) -> Image.Image:
    """The image with its transparent parts white, as on the page."""

    if not image.has_transparency_data:
        return image
    layer = image.convert("RGBA")
    page = Image.new("RGBA", layer.size, "white")
    flat = Image.alpha_composite(page, layer).convert("RGB")
    flat.info["icc_profile"] = image.info.get("icc_profile")
    return flat


def _in_srgb(image: Image.Image) -> Image.Image:
    """The image in RGB, its colours converted from the profile it carries.

    Converted rather than passed along with the profile, which a model may ignore.
    """

    profile = image.info.pop("icc_profile", None)
    if profile:
        try:
            converted = ImageCms.profileToProfile(
                image,
                ImageCms.ImageCmsProfile(io.BytesIO(profile)),
                ImageCms.createProfile("sRGB"),
                outputMode="RGB",
            )
            if converted is not None:
                return converted
        except (ImageCms.PyCMSError, OSError):
            logger.info("Ignoring an image's unusable colour profile")
    return image.convert("RGB")
