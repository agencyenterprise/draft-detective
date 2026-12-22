import logging
from typing import Protocol

import aiofiles

logger = logging.getLogger(__name__)


class FileConverterProtocol(Protocol):
    async def convert_to_markdown(self, file_path: str) -> str: ...


def is_pdf(file_path: str) -> bool:
    """Whether the file is a PDF, by its name or, failing that, its first bytes.

    An upload sent without a file name is stored without an extension.
    """
    if file_path.lower().endswith(".pdf"):
        return True
    try:
        with open(file_path, "rb") as file:
            return file.read(64).lstrip().startswith(b"%PDF-")
    except OSError:
        return False


def default_converter(file_path: str) -> str:
    """The converter that keeps the most structure for this type of file."""
    if is_pdf(file_path):
        return "opendataloader"
    return "markitdown"


async def convert_to_markdown(
    file_path: str, converter: str | None = None, keep_data_uris: bool = False
) -> str:
    """
    Convert a file to markdown, with ``default_converter`` unless one is given.

    'opendataloader' reads PDFs and 'markitdown' every other format, never PDFs.
    'pypdfium' is the exception, for a project's supporting PDFs: text only, but
    fast and light enough for the hundreds a project can hold.

    keep_data_uris keeps embedded images as full base64 data URIs instead of
    truncated stubs (markitdown) or nothing (opendataloader), for callers that
    extract the images afterwards. It never changes the output's line count.
    """
    if file_path.lower().endswith((".md", ".markdown")):
        logger.info(f"File '{file_path}' is already markdown, reading directly")
        async with aiofiles.open(file_path, encoding="utf-8") as f:
            return await f.read()

    converter = converter or default_converter(file_path)
    logger.info(
        f"Converting file '{file_path}' to markdown using converter: '{converter}'"
    )

    if converter == "markitdown":
        from lib.services.converters.markitdown import markitdown_converter  # noqa: PLC0415  circular: the converter imports this module

        return await markitdown_converter.convert_to_markdown(
            file_path, keep_data_uris=keep_data_uris
        )

    if converter == "pypdfium":
        from lib.services.converters.pypdfium import pypdfium_converter  # noqa: PLC0415  circular: the converter imports this module

        return await pypdfium_converter.convert_to_markdown(file_path)

    if converter == "opendataloader":
        from lib.services.converters.opendataloader import opendataloader_converter  # noqa: PLC0415  circular: the converter imports this module

        return await opendataloader_converter.convert_to_markdown(
            file_path, keep_data_uris=keep_data_uris
        )

    raise ValueError(
        f"Invalid file converter: '{converter}'. "
        f"Supported converters: 'markitdown', 'pypdfium', 'opendataloader'."
    )
