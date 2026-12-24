"""Text of a document attached in the chat, via the same converter projects use.

The page used to extract attachments in a Next.js route with mammoth and unpdf.
Going through the app's converters instead gives the agent the headings and tables the
workflows see, and keeps one conversion path for the whole product.
"""

import asyncio
import tempfile
from pathlib import Path

from markitdown import FileConversionException
from pypdfium2 import PdfiumError  # type: ignore[import-untyped]

from lib.services.converters.base import convert_to_markdown

SUPPORTED_SUFFIXES = frozenset({".pdf", ".docx"})


class UnsupportedDocumentError(ValueError):
    """The file type is not one the chat accepts."""


class UnreadableDocumentError(ValueError):
    """The file has a supported name, but no converter could read it."""


class EmptyDocumentError(ValueError):
    """The file converted, but to nothing: a scanned PDF, or a blank document."""


async def extract_markdown(filename: str, data: bytes) -> str:
    suffix = Path(filename).suffix.lower()
    if suffix not in SUPPORTED_SUFFIXES:
        raise UnsupportedDocumentError("Only PDF and DOCX files are supported.")

    with tempfile.TemporaryDirectory(prefix="dd-chat-extract-") as directory:
        path = Path(directory) / f"upload{suffix}"
        await asyncio.to_thread(path.write_bytes, data)
        try:
            markdown = await convert_to_markdown(str(path))
        except (FileConversionException, PdfiumError) as error:
            raise UnreadableDocumentError(
                f"The file could not be read as a {suffix[1:].upper()} document."
            ) from error

    markdown = markdown.strip()
    if not markdown:
        raise EmptyDocumentError("No text could be extracted from the document.")
    return markdown
