import asyncio
import logging
import re

from markitdown import (
    PRIORITY_SPECIFIC_FILE_FORMAT,
    DocumentConverter,
    DocumentConverterResult,
    MarkItDown,
    StreamInfo,
)
from markitdown.converters import ZipConverter

from lib.services.converters.archive_limits import check_archive_expansion
from lib.services.converters.base import FileConverterProtocol
from lib.services.converters.docx_equations import convert_docx_equations

logger = logging.getLogger(__name__)

_URL_ESCAPED_UNDERSCORE_RE = re.compile(r"(https?://\S+)")


def _fix_escaped_underscores_in_urls(markdown: str) -> str:
    r"""Markitdown escapes underscores inside URLs (e.g. foo\_bar). Restore them."""

    def _unescape(match: re.Match) -> str:
        return match.group(0).replace(r"\_", "_")

    return _URL_ESCAPED_UNDERSCORE_RE.sub(_unescape, markdown)


class _MarkItDownWithoutArchives(MarkItDown):
    """MarkItDown that never opens a .zip to convert the files inside it.

    ``check_archive_expansion`` reads only the outer archive's directory, and
    MarkItDown's ``ZipConverter`` inflates each member whole and converts it
    again: a zip stored inside a zip is opened past that check. A 600 KB upload
    of a zip holding a zip bomb took 4.3 GB to convert. It also takes over a
    file named .docx that is a zip but not a Word document. No upload form
    accepts .zip, so nothing a user can do relies on it.
    """

    def register_converter(
        self,
        converter: DocumentConverter,
        *,
        priority: float = PRIORITY_SPECIFIC_FILE_FORMAT,
    ) -> None:
        if isinstance(converter, ZipConverter):
            return
        super().register_converter(converter, priority=priority)


class MarkitdownFileConverter(FileConverterProtocol):
    def __init__(self):
        self.converter = _MarkItDownWithoutArchives(enable_plugins=False)

    async def convert_to_markdown(
        self, file_path: str, keep_data_uris: bool = False, keep_equations: bool = True
    ) -> str:
        # keep_data_uris=False truncates embedded images to a useless
        # `data:image/png;base64...` stub; True keeps the full payload so the
        # caller can extract the bytes. Either way the image stays on a single
        # markdown line, so line numbers are identical between the two modes.
        # keep_equations=False leaves equations to MarkItDown alone, which drops
        # them all when one fails: only for matching markdown converted that way.
        result = await asyncio.to_thread(
            self._convert, file_path, keep_data_uris, keep_equations
        )
        return _fix_escaped_underscores_in_urls(result.markdown)

    def _convert(
        self, file_path: str, keep_data_uris: bool, keep_equations: bool
    ) -> DocumentConverterResult:
        check_archive_expansion(file_path)
        if keep_equations and file_path.lower().endswith(".docx"):
            try:
                with_equations = convert_docx_equations(file_path)
            except Exception:
                logger.exception("Equation pre-processing failed for %s", file_path)
                with_equations = None
            if with_equations is not None:
                return self.converter.convert_stream(
                    with_equations,
                    stream_info=StreamInfo(extension=".docx"),
                    keep_data_uris=keep_data_uris,
                )
        return self.converter.convert(file_path, keep_data_uris=keep_data_uris)


markitdown_converter = MarkitdownFileConverter()
