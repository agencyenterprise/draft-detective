"""Unit tests for `lib.services.converters.base` dispatch."""

from unittest.mock import AsyncMock, patch

import pytest

from lib.services.converters.base import (
    convert_to_markdown,
    default_converter,
    is_pdf,
)


@pytest.mark.asyncio
async def test_markdown_files_are_read_verbatim(tmp_path):
    path = tmp_path / "doc.md"
    path.write_text("# Already markdown\n", encoding="utf-8")

    assert await convert_to_markdown(str(path)) == "# Already markdown\n"


@pytest.mark.asyncio
async def test_markitdown_dispatch_threads_keep_data_uris():
    with patch(
        "lib.services.converters.markitdown.markitdown_converter.convert_to_markdown",
        new=AsyncMock(return_value="converted"),
    ) as converter_mock:
        result = await convert_to_markdown(
            "/tmp/doc.docx", converter="markitdown", keep_data_uris=True
        )

    assert result == "converted"
    converter_mock.assert_awaited_once_with("/tmp/doc.docx", keep_data_uris=True)


@pytest.mark.asyncio
async def test_pypdfium_dispatch():
    with patch(
        "lib.services.converters.pypdfium.pypdfium_converter.convert_to_markdown",
        new=AsyncMock(return_value="pdf text"),
    ) as converter_mock:
        result = await convert_to_markdown("/tmp/doc.pdf", converter="pypdfium")

    assert result == "pdf text"
    converter_mock.assert_awaited_once_with("/tmp/doc.pdf")


@pytest.mark.asyncio
async def test_opendataloader_dispatch_threads_keep_data_uris():
    with patch(
        "lib.services.converters.opendataloader.opendataloader_converter.convert_to_markdown",
        new=AsyncMock(return_value="converted"),
    ) as converter_mock:
        result = await convert_to_markdown(
            "/tmp/doc.pdf", converter="opendataloader", keep_data_uris=True
        )

    assert result == "converted"
    converter_mock.assert_awaited_once_with("/tmp/doc.pdf", keep_data_uris=True)


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("/tmp/doc.pdf", "opendataloader"),
        ("/tmp/DOC.PDF", "opendataloader"),
        ("/tmp/doc.docx", "markitdown"),
        ("/tmp/doc.html", "markitdown"),
    ],
)
def test_default_converter(path, expected):
    assert default_converter(path) == expected


@pytest.mark.asyncio
async def test_unknown_converter_is_rejected():
    with pytest.raises(ValueError, match="Invalid file converter"):
        await convert_to_markdown("/tmp/doc.docx", converter="pandoc")


@pytest.mark.parametrize(
    ("content", "expected"),
    [(b"%PDF-1.7\n", True), (b"\r\n%PDF-1.4\n", True), (b"About %PDF- files", False)],
)
def test_a_file_without_an_extension_is_recognised_by_its_content(
    tmp_path, content, expected
):
    stored = tmp_path / "0a1b2c"
    stored.write_bytes(content)

    assert is_pdf(str(stored)) is expected
    assert default_converter(str(stored)) == (
        "opendataloader" if expected else "markitdown"
    )
