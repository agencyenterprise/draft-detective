"""Large images are scaled down until a model request can carry them."""

import io
import os

from PIL import Image

from lib.services.files.image_shrinking import shrink_image


def encoded(image: Image.Image, image_format: str = "PNG") -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format=image_format)
    return buffer.getvalue()


def noise(width: int, height: int) -> Image.Image:
    """An image PNG can't compress, like a photograph."""

    return Image.frombytes("RGB", (width, height), os.urandom(width * height * 3))


def opened(content: bytes) -> Image.Image:
    return Image.open(io.BytesIO(content))


def test_a_chart_is_scaled_down_and_stays_a_png() -> None:
    shrunk = shrink_image(encoded(Image.new("RGB", (4000, 3000), "red")), 1_000_000)

    assert shrunk is not None
    content, mime_type = shrunk
    assert mime_type == "image/png"
    assert opened(content).size == (2048, 1536)


def test_a_photograph_becomes_a_jpeg_that_fits() -> None:
    original = encoded(noise(1500, 1000))
    shrunk = shrink_image(original, 2_000_000)

    assert shrunk is not None
    content, mime_type = shrunk
    assert mime_type == "image/jpeg" and opened(content).format == "JPEG"
    assert len(content) <= 2_000_000 < len(original)


def test_transparency_becomes_white_as_on_the_page() -> None:
    shrunk = shrink_image(encoded(Image.new("RGBA", (10, 10), (0, 0, 0, 0))), 10_000)

    assert shrunk is not None
    assert opened(shrunk[0]).convert("RGB").getpixel((5, 5)) == (255, 255, 255)


def test_what_cannot_be_read_or_made_to_fit_is_none() -> None:
    assert shrink_image(b"not an image", 1_000_000) is None
    assert shrink_image(encoded(noise(200, 200)), 10) is None
