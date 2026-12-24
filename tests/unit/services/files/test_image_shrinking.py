"""Large images are scaled down until a model request can carry them."""

import asyncio
import fcntl
import io
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from PIL import Image, ImageCms

from lib.services.files import image_shrinking
from lib.services.files.image_shrinking import shrink_image, shrink_image_in_turn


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


def test_a_photo_over_the_memory_limit_is_decoded_at_a_smaller_size() -> None:
    photo = Image.new("RGB", (1600, 1200), "red")
    with (
        patch.object(image_shrinking, "_LONGEST_SIDES", (100,)),
        patch.object(image_shrinking, "_MAX_DECODED_BYTES", 500_000),
    ):
        shrunk = shrink_image(encoded(photo, "JPEG"), 100_000)
        assert shrink_image(encoded(photo), 100_000) is None, "a PNG can't be"

    assert shrunk is not None
    assert opened(shrunk[0]).size == (100, 75)


def test_a_wide_photo_is_decoded_at_a_smaller_size_too() -> None:
    """Its short side is under what a square of the size kept would ask for."""

    photo = encoded(Image.new("RGB", (390, 130), "red"), "JPEG")
    with (
        patch.object(image_shrinking, "_LONGEST_SIDES", (100,)),
        patch.object(image_shrinking, "_MAX_DECODED_BYTES", 390 * 130 * 4 - 1),
    ):
        shrunk = shrink_image(photo, 100_000)

    assert shrunk is not None
    assert opened(shrunk[0]).size == (100, 33)


def test_the_memory_limit_counts_what_each_kind_of_image_takes() -> None:
    size = (100, 100)
    with patch.object(image_shrinking, "_MAX_DECODED_BYTES", 40_000):
        assert shrink_image(encoded(Image.new("L", size)), 100_000) is not None
        assert shrink_image(encoded(Image.new("RGB", size)), 100_000) is not None
        assert shrink_image(encoded(Image.new("RGBA", size)), 100_000) is None


def test_a_rotated_photo_is_turned_upright() -> None:
    exif = Image.Exif()
    exif[0x0112] = 6
    buffer = io.BytesIO()
    Image.new("RGB", (400, 200)).save(buffer, format="JPEG", exif=exif)

    shrunk = shrink_image(buffer.getvalue(), 100_000)

    assert shrunk is not None
    assert opened(shrunk[0]).size == (200, 400)


def test_colours_are_converted_from_the_images_own_profile() -> None:
    """A profile in which the stored values mean something else than in sRGB."""

    lab = ImageCms.ImageCmsProfile(ImageCms.createProfile("LAB"))
    stored = Image.new("LAB", (20, 20), (128, 128, 128))
    buffer = io.BytesIO()
    stored.save(buffer, format="TIFF", icc_profile=lab.tobytes())

    shrunk = shrink_image(buffer.getvalue(), 100_000)

    assert shrunk is not None
    pixel = opened(shrunk[0]).convert("RGB").getpixel((5, 5))
    assert isinstance(pixel, tuple)
    # L* of 50 is a mid grey, 119 in sRGB; read as plain values it would be 128.
    assert all(abs(channel - 119) <= 3 for channel in pixel)


def test_an_unusable_profile_does_not_lose_the_image() -> None:
    buffer = io.BytesIO()
    Image.new("RGB", (20, 20), "red").save(buffer, format="PNG", icc_profile=b"junk")

    shrunk = shrink_image(buffer.getvalue(), 100_000)

    assert shrunk is not None
    assert opened(shrunk[0]).getpixel((5, 5)) == (255, 0, 0)


def test_a_16_bit_grey_image_keeps_its_shades() -> None:
    row = b"\x00\x40" * 1500 + b"\x00\xc0" * 1500
    scan = Image.frombytes("I;16", (3000, 20), row * 20)

    shrunk = shrink_image(encoded(scan), 100_000)

    assert shrunk is not None
    picture = opened(shrunk[0])
    assert picture.getpixel((5, 5)) == (0x40, 0x40, 0x40)
    assert picture.getpixel((2000, 5)) == (0xC0, 0xC0, 0xC0)


@pytest.mark.asyncio
async def test_images_wait_their_turn_without_holding_the_shared_threads(
    tmp_path: Path,
) -> None:
    started = threading.Event()
    release = threading.Event()
    running = 0
    most = 0

    def scaled_down(content: bytes) -> Any:
        nonlocal running, most
        running += 1
        most = max(most, running)
        started.set()
        release.wait(5)
        running -= 1
        return None

    asyncio.get_running_loop().set_default_executor(ThreadPoolExecutor(2))
    with (
        patch.object(image_shrinking, "_scaled_down", scaled_down),
        # A semaphore belongs to the event loop it is first waited on in.
        patch.object(image_shrinking, "_SHRINK_SLOT", asyncio.Semaphore(1)),
        patch.object(image_shrinking, "_LOCK_PATH", tmp_path / "lock"),
    ):
        shrinking = asyncio.gather(*(shrink_image_in_turn(b"", 1) for _ in range(4)))
        try:
            # One image holds a shared thread; the other is free while the rest wait.
            assert await asyncio.wait_for(asyncio.to_thread(started.wait, 2), 3)
        finally:
            release.set()
            await shrinking

    assert most == 1


@pytest.mark.asyncio
async def test_an_image_waits_for_the_one_another_worker_is_shrinking(
    tmp_path: Path,
) -> None:
    content = encoded(Image.new("RGB", (20, 20), "red"))
    path = tmp_path / "lock"
    with (
        patch.object(image_shrinking, "_SHRINK_SLOT", asyncio.Semaphore(1)),
        patch.object(image_shrinking, "_LOCK_PATH", path),
    ):
        # A lock belongs to the open file, so this one stands for another process's.
        with path.open("w") as another_worker:
            fcntl.flock(another_worker, fcntl.LOCK_EX)
            waiting = asyncio.create_task(shrink_image_in_turn(content, 100_000))
            done, _ = await asyncio.wait({waiting}, timeout=0.2)
            assert not done
        assert await asyncio.wait_for(waiting, 5) is not None
