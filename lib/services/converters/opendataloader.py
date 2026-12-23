"""PDF to markdown through OpenDataLoader, for every PDF but the supporting ones.

It puts each paragraph on one line and marks the headings, which quote matching
and section reading depend on; pypdfium keeps the PDF's line breaks and finds
no headings, so it is only the fallback.

OpenDataLoader is a Java program. Both it and the Java it runs on (jdk4py) come
as Python wheels, so ``uv sync`` installs everything. Each conversion is its own
process, which gives its memory back when it ends.
"""

import asyncio
import fcntl
import html
import json
import logging
import re
import subprocess
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager
from importlib import resources
from pathlib import Path
from typing import Any

import jdk4py
from pydantic import BaseModel

from lib.config.env import config
from lib.services.converters.base import FileConverterProtocol
from lib.services.converters.pdf_image_crops import (
    Box,
    PicturePlace,
    crop_pictures,
    picture_digest,
)
from lib.services.converters.pdf_images import drop_decorative_images, flatten_on_white
from lib.services.converters.pdf_text_check import count_lost_lines
from lib.services.converters.pypdfium import pypdfium_converter, run_holding_pdfium

logger = logging.getLogger(__name__)

# Java's heap; the whole process peaks about 100 MB above it. A 226-page report
# converts within 512 MB.
_MAX_HEAP = "768m"

# For both readings of a PDF, while the others wait. A 226-page report takes about
# 8 seconds.
_TIMEOUT_SECONDS = 120

# The reading that follows the PDF's tags is kept with a few headings fewer than
# the other one, which also marks some lines that aren't headings.
_MIN_HEADINGS_SHARE = 0.8

# More missing lines than both of these, and the plain text is used instead. In the
# 14 reports measured, the reading kept misses one line at most.
_MAX_LOST_LINES = 2
_MAX_LOST_SHARE = 0.01

_IMAGE_DATA_RE = re.compile(r"(\(data:image/[\w.+-]+;base64,[A-Za-z0-9+/=]+\))")
_ESCAPED_TAG_START_RE = re.compile(r"&lt;(?=[A-Za-z/!?])")

# Letters printed joined, which OpenDataLoader copies as one character: "brie\ufb02y".
_LIGATURES = str.maketrans(
    {
        "\ufb00": "ff",
        "\ufb01": "fi",
        "\ufb02": "fl",
        "\ufb03": "ffi",
        "\ufb04": "ffl",
        "\ufb05": "st",
        "\ufb06": "st",
    }
)

_HEADING_RE = re.compile(r"^#{1,6} ", re.MULTILINE)

# PARALLEL_PDF_CONVERSIONS PDFs at a time across the API's worker processes,
# which share one container's CPU and memory: the semaphore queues the PDFs of
# this process without holding threads, and one lock file per slot queues the
# processes. A conversion uses about 2 CPU cores and 0.5 to 0.9 GB while it runs,
# so on 4 cores a second one adds 60% throughput and a third almost nothing.
_CONVERSION_SLOTS = asyncio.Semaphore(config.PARALLEL_PDF_CONVERSIONS)
_LOCK_DIR = Path(tempfile.gettempdir())
_SLOT_POLL_SECONDS = 0.25


class _Reading(BaseModel):
    markdown: str
    pictures: list[PicturePlace] = []


class OpenDataLoaderFileConverter(FileConverterProtocol):
    async def convert_to_markdown(
        self, file_path: str, keep_data_uris: bool = False
    ) -> str:
        """The PDF as markdown, or as pypdfium's plain text if OpenDataLoader fails.

        keep_data_uris embeds the PDF's pictures as data URIs, cropped as its
        pages show them and without the decorative ones. Otherwise pictures are
        left out. Raises PdfiumError on a file that pypdfium can't open, such as
        a truncated one.
        """
        pdf_text = await pypdfium_converter.convert_to_markdown(file_path)
        try:
            async with _CONVERSION_SLOTS:
                reading = await asyncio.to_thread(
                    _convert_holding_the_lock, file_path, pdf_text, keep_data_uris
                )
        except Exception:
            logger.exception(
                "OpenDataLoader could not convert %s; using pypdfium", file_path
            )
            return pdf_text
        if not reading.pictures:
            return reading.markdown
        markdown = reading.markdown
        try:
            markdown = await run_holding_pdfium(
                crop_pictures, markdown, reading.pictures, file_path
            )
        except Exception:
            logger.exception("Could not crop the pictures of %s", file_path)
        return await asyncio.to_thread(flatten_on_white, markdown)


@contextmanager
def _conversion_slot() -> Iterator[None]:
    """Hold one of the container's conversion slots, waiting until one is free."""
    while True:
        for index in range(config.PARALLEL_PDF_CONVERSIONS):
            lock = (_LOCK_DIR / f"draft-detective-opendataloader-{index}.lock").open(
                "w"
            )
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                lock.close()
                continue
            try:
                yield
            finally:
                lock.close()  # closing the file releases its lock
            return
        time.sleep(_SLOT_POLL_SECONDS)


def _convert_holding_the_lock(
    file_path: str, pdf_text: str, with_images: bool
) -> _Reading:
    with _conversion_slot():
        deadline = time.monotonic() + _TIMEOUT_SECONDS
        by_layout = _run_or_none(file_path, with_images, False, deadline)
        by_tags = _run_or_none(file_path, with_images, True, deadline)
        if by_layout is not None and by_tags is not None:
            reading = _better_reading(by_layout, by_tags, pdf_text)
        elif by_layout is not None:
            reading = by_layout
        elif by_tags is not None:
            reading = by_tags
        else:
            raise RuntimeError("Both OpenDataLoader readings failed")
        _check_is_complete(reading, pdf_text)
        reading.markdown = drop_decorative_images(reading.markdown)
        return reading


def _better_reading(by_layout: _Reading, by_tags: _Reading, pdf_text: str) -> _Reading:
    """The reading by the PDF's accessibility tags, unless the tags are poor.

    Good tags give better tables and headings than the page layout does. Poor
    ones lose paragraphs or nearly all headings, and nothing in the PDF says
    which kind it has, so both readings are checked against its text.

    Too few headings rule the tags out even when they lose fewer lines: a line or
    two is within the check's error, and without headings no section is found.
    """
    lost_by_layout = count_lost_lines(by_layout.markdown, pdf_text)
    lost_by_tags = count_lost_lines(by_tags.markdown, pdf_text)
    headings_by_layout = len(_HEADING_RE.findall(by_layout.markdown))
    headings_by_tags = len(_HEADING_RE.findall(by_tags.markdown))
    use_tags = (
        lost_by_tags <= lost_by_layout
        and headings_by_tags >= _MIN_HEADINGS_SHARE * headings_by_layout
    )
    logger.info(
        "OpenDataLoader: kept the reading by %s (lines lost: layout %d, tags %d; "
        "headings: layout %d, tags %d)",
        "tags" if use_tags else "layout",
        lost_by_layout,
        lost_by_tags,
        headings_by_layout,
        headings_by_tags,
    )
    return by_tags if use_tags else by_layout


def _check_is_complete(reading: _Reading, pdf_text: str) -> None:
    lost = count_lost_lines(reading.markdown, pdf_text)
    total = count_lost_lines("", pdf_text)
    if lost > max(_MAX_LOST_LINES, _MAX_LOST_SHARE * total):
        raise RuntimeError(f"OpenDataLoader lost {lost} of {total} lines of text")


def _run_or_none(
    file_path: str, with_images: bool, use_tags: bool, deadline: float
) -> _Reading | None:
    """One reading of the PDF; None if it fails, since the other may still work."""
    try:
        timeout = deadline - time.monotonic()
        if timeout <= 0:
            raise TimeoutError("No time left after the other reading")
        return _run(file_path, with_images, use_tags, timeout)
    except Exception:
        logger.warning(
            "OpenDataLoader's reading by %s failed for %s",
            "tags" if use_tags else "layout",
            file_path,
            exc_info=True,
        )
        return None


def _run(
    file_path: str,
    with_images: bool,
    use_tags: bool,
    timeout: float = _TIMEOUT_SECONDS,
) -> _Reading:
    # The package's own convert() needs `java` on the PATH and can't cap its
    # memory, so its program is started directly.
    jar = resources.files("opendataloader_pdf") / "jar" / "opendataloader-pdf-cli.jar"
    with (
        resources.as_file(jar) as jar_path,
        tempfile.TemporaryDirectory(prefix="opendataloader-") as output_dir,
    ):
        # The program only opens files named .pdf, and not every upload is.
        source = Path(output_dir) / "document.pdf"
        source.symlink_to(Path(file_path).absolute())
        command = [
            str(jdk4py.JAVA),
            f"-Xmx{_MAX_HEAP}",
            "-Djava.awt.headless=true",
            f"-Djava.io.tmpdir={output_dir}",
            "-jar",
            str(jar_path),
            str(source),
            *("--output-dir", output_dir),
            *("--format", "markdown,json" if with_images else "markdown"),
            *("--table-method", "cluster"),
            *("--image-output", "embedded" if with_images else "off"),
        ]
        if use_tags:
            command.append("--use-struct-tree")
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=timeout,
        )
        output = next(Path(output_dir).glob("*.md"), None)
        if result.returncode != 0 or output is None:
            raise RuntimeError(
                f"OpenDataLoader exited with {result.returncode}: "
                f"{result.stderr[-1000:]}"
            )
        markdown = _as_printed(output.read_text(encoding="utf-8"))
        if not markdown.strip():
            raise RuntimeError("OpenDataLoader found nothing in the PDF")
        pictures: list[PicturePlace] = []
        if with_images:
            layout = output.with_suffix(".json").read_text(encoding="utf-8")
            pictures = _picture_places(json.loads(layout))
        return _Reading(markdown=markdown, pictures=pictures)


def _as_printed(markdown: str) -> str:
    """``markdown`` with the characters the PDF prints, so quotes match.

    Undoes ligatures and escaped &, < and >. A < that would open a tag stays
    escaped: a printed <name> would otherwise vanish as HTML when displayed.

    Skips the pictures' data, which can be tens of megabytes: going through it
    blocks every other thread for seconds, and the server kills a worker that
    doesn't answer for five.
    """
    pieces = _IMAGE_DATA_RE.split(markdown)
    for index in range(0, len(pieces), 2):  # The odd ones are the pictures.
        kept = _ESCAPED_TAG_START_RE.sub("&amp;lt;", pieces[index])
        pieces[index] = html.unescape(kept).translate(_LIGATURES)
    return "".join(pieces)


def _picture_places(node: Any) -> list[PicturePlace]:
    """Every picture in OpenDataLoader's JSON tree, in reading order."""
    if isinstance(node, list):
        return [place for child in node for place in _picture_places(child)]
    if not isinstance(node, dict):
        return []
    if node.get("type") == "image" and node.get("data"):
        return [
            PicturePlace(
                page=node["page number"],
                box=Box(*node["bounding box"]),
                digest=picture_digest(node["data"]),
            )
        ]
    return [place for child in node.values() for place in _picture_places(child)]


opendataloader_converter = OpenDataLoaderFileConverter()
