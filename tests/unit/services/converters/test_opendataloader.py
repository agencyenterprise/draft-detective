"""Unit tests for the OpenDataLoader PDF converter.

The first test runs the real program: it proves the bundled Java starts and that
the options are the ones this version of OpenDataLoader accepts.
"""

import asyncio
import html
import shutil
import subprocess
import threading
import time
from pathlib import Path
from unittest.mock import patch

import pytest
from pypdfium2 import PdfiumError  # type: ignore[import-untyped]

from lib.services.converters.base import convert_to_markdown
from lib.services.converters.opendataloader import (
    _as_printed,
    _better_reading,
    _convert_holding_the_slot,
    _Reading,
    _run,
    opendataloader_converter,
)
from lib.services.converters.pypdfium import pypdfium_converter
from tests.conftest import TESTS_DIR

MODULE = "lib.services.converters.opendataloader"
PDF = str(TESTS_DIR / "evals/data/geopolitics-of-agi-minimal-1/ref27.pdf")

FIRST = "The first paragraph is long enough to be compared with the converted text."
SECOND = "Another paragraph follows it, and also has to survive the conversion whole."
PDF_TEXT = f"{FIRST}\r\n{SECOND}\r\n"


@pytest.mark.asyncio
async def test_converts_a_pdf_with_whole_paragraphs_on_one_line():
    markdown = await opendataloader_converter.convert_to_markdown(PDF)

    assert "# We Need to Control AI Agents Now" in markdown.splitlines()
    assert any(
        "bots briefly wiped out $1 trillion of value across the NASDAQ" in line
        for line in markdown.splitlines()
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "failure",
    [
        subprocess.TimeoutExpired("java", 180),
        FileNotFoundError("java"),
        RuntimeError("OpenDataLoader exited with 1"),
    ],
)
async def test_falls_back_to_pypdfium_when_it_fails(failure):
    with patch(f"{MODULE}._run", side_effect=failure):
        result = await opendataloader_converter.convert_to_markdown(PDF)

    assert result == await pypdfium_converter.convert_to_markdown(PDF)
    assert "We Need to Control AI Agents Now" in result


@pytest.mark.asyncio
@pytest.mark.parametrize("failing_tags", [True, False])
async def test_uses_the_other_reading_when_one_fails(failing_tags):
    pdf_text = await pypdfium_converter.convert_to_markdown(PDF)
    complete = f"# The reading that worked\n\n{pdf_text}"

    def run(_path: str, _images: bool, use_tags: bool, _timeout: float) -> _Reading:
        if use_tags == failing_tags:
            raise RuntimeError("OpenDataLoader exited with 1")
        return _Reading(markdown=complete)

    with patch(f"{MODULE}._run", side_effect=run):
        result = await opendataloader_converter.convert_to_markdown(PDF)

    assert result == complete


@pytest.mark.asyncio
async def test_a_file_pypdfium_cannot_open_is_an_error(tmp_path):
    truncated = tmp_path / "cut.pdf"
    truncated.write_bytes(Path(PDF).read_bytes()[:20_000])

    with pytest.raises(PdfiumError):
        await opendataloader_converter.convert_to_markdown(str(truncated))


def test_a_failed_run_raises_with_the_program_error(tmp_path):
    broken = tmp_path / "broken.pdf"
    broken.write_text("not a pdf")

    with pytest.raises(RuntimeError, match="OpenDataLoader exited with"):
        _run(str(broken), with_images=False, use_tags=False)


@pytest.mark.asyncio
@pytest.mark.parametrize("failing_tags", [None, True, False])
async def test_uses_the_plain_text_when_the_reading_lost_paragraphs(failing_tags):
    def run(_path: str, _images: bool, use_tags: bool, _timeout: float) -> _Reading:
        if use_tags == failing_tags:
            raise RuntimeError("OpenDataLoader exited with 1")
        return _Reading(markdown="# We Need to Control AI Agents Now")

    with patch(f"{MODULE}._run", side_effect=run):
        result = await opendataloader_converter.convert_to_markdown(PDF)

    assert result == await pypdfium_converter.convert_to_markdown(PDF)


@pytest.mark.asyncio
async def test_both_readings_share_one_time_limit():
    calls: list[bool] = []

    def run(_path: str, _images: bool, use_tags: bool, timeout: float) -> _Reading:
        calls.append(use_tags)
        time.sleep(timeout)
        raise subprocess.TimeoutExpired("java", timeout)

    with (
        patch(f"{MODULE}._TIMEOUT_SECONDS", 0.05),
        patch(f"{MODULE}._run", side_effect=run),
    ):
        result = await opendataloader_converter.convert_to_markdown(PDF)

    assert calls == [False]
    assert result == await pypdfium_converter.convert_to_markdown(PDF)


@pytest.mark.asyncio
async def test_converts_a_pdf_stored_without_an_extension(tmp_path):
    stored = tmp_path / "0a1b2c"
    shutil.copyfile(PDF, stored)

    markdown = await convert_to_markdown(str(stored))

    assert "# We Need to Control AI Agents Now" in markdown.splitlines()


def test_a_blank_reading_is_a_failure(tmp_path):
    def write_nothing(command: list[str], **_: object) -> object:
        output_dir = Path(command[command.index("--output-dir") + 1])
        (output_dir / "a.md").write_text("\n\n")
        return subprocess.CompletedProcess(command, 0, "", "")

    with (
        patch(f"{MODULE}.subprocess.run", side_effect=write_nothing),
        pytest.raises(RuntimeError, match="found nothing"),
    ):
        _run(PDF, with_images=False, use_tags=True)


def test_keeps_the_tagged_reading_when_it_is_complete():
    by_layout = _Reading(markdown=f"# Title\n\n{FIRST}\n\n{SECOND}")
    by_tags = _Reading(markdown=f"## Title\n\n{FIRST}\n\n{SECOND}")

    assert _better_reading(by_layout, by_tags, PDF_TEXT) == by_tags


def test_drops_the_tagged_reading_when_it_loses_a_paragraph():
    by_layout = _Reading(markdown=f"# Title\n\n{FIRST}\n\n{SECOND}")
    by_tags = _Reading(markdown=f"# Title\n\n{FIRST}")

    assert _better_reading(by_layout, by_tags, PDF_TEXT) == by_layout


@pytest.mark.parametrize(("tagged_headings", "kept"), [(8, True), (7, False)])
def test_drops_the_tagged_reading_when_it_loses_headings(tagged_headings, kept):
    body = f"{FIRST}\n\n{SECOND}"
    by_layout = _Reading(markdown="# Heading\n\n" * 10 + body)
    by_tags = _Reading(markdown="# Heading\n\n" * tagged_headings + body)

    chosen = _better_reading(by_layout, by_tags, PDF_TEXT)

    assert chosen == (by_tags if kept else by_layout)


@pytest.mark.parametrize(
    ("escaped", "printed"),
    [
        (
            "R&amp;D spending, p &lt; 0.05 and n&gt;30",
            "R&D spending, p < 0.05 and n>30",
        ),
        ("a brie\ufb02y noted e\ufb00ect", "a briefly noted effect"),
        ("Replace &lt;name&gt; and &lt;/p&gt;.", "Replace &lt;name> and &lt;/p>."),
        ("|One<br>two|", "|One<br>two|"),
    ],
)
def test_text_reads_as_printed_without_turning_into_html(escaped, printed):
    assert _as_printed(escaped) == printed


def test_cleaning_the_text_never_goes_through_the_pictures_data():
    picture = "![a](data:image/png;base64,AAAA)"

    with patch(f"{MODULE}.html.unescape", side_effect=html.unescape) as unescape:
        result = _as_printed(f"R&amp;D {picture} e\ufb00ect {picture} p &lt; 0.05")

    assert result == f"R&D {picture} effect {picture} p < 0.05"
    assert not any("AAAA" in call.args[0] for call in unescape.call_args_list)


def test_text_that_mentions_a_data_uri_is_still_cleaned():
    text = "Use (data:image/ for R&amp;D, an e\ufb00ect (as shown)"

    assert _as_printed(text) == "Use (data:image/ for R&D, an effect (as shown)"


@pytest.mark.asyncio
async def test_a_cancelled_conversion_keeps_its_slot_until_its_thread_ends():
    finish = threading.Event()
    reading = _Reading(markdown="done")
    slot = asyncio.Semaphore(1)
    with (
        patch(f"{MODULE}._CONVERSION_SLOT", slot),
        patch(f"{MODULE}._convert", lambda *_: finish.wait(5) and reading),
    ):
        caller = asyncio.create_task(_convert_holding_the_slot(PDF, "", False))
        await asyncio.sleep(0.05)
        caller.cancel()
        with pytest.raises(asyncio.CancelledError):
            await caller
        assert slot.locked()  # the thread, and its Java program, still run

        finish.set()
        async with asyncio.timeout(2):
            async with slot:
                pass
