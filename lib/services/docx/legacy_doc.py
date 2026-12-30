"""Give the export a .docx it can open when the main file is a Word 97 binary."""

import tempfile
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from lib.models.file import File
from lib.services.converters.docx_preprocessor import docx_preprocessor
from lib.services.storage.current import get_storage

LEGACY_DOC_MIME = "application/msword"
# Every Word 97-2003 binary is an OLE compound file, and starts with this.
_OLE_SIGNATURE = bytes.fromhex("d0cf11e0a1b11ae1")


def _is_ole_file(path: str) -> bool:
    with open(path, "rb") as f:
        return f.read(len(_OLE_SIGNATURE)) == _OLE_SIGNATURE


def needs_libreoffice(path: str, file_type: str) -> bool:
    """Whether the file's markdown came from a LibreOffice conversion.

    Mirrors ingestion, which converts an ``application/msword`` ``.doc`` with
    LibreOffice before making markdown, so the export must read that same
    conversion for issue line numbers to land on the right paragraphs. A file
    that is an OLE binary whatever its label is converted too: python-docx
    cannot open one at all.
    """
    labelled_legacy = (
        file_type == LEGACY_DOC_MIME and Path(path).suffix.lower() == ".doc"
    )
    return labelled_legacy or _is_ole_file(path)


@asynccontextmanager
async def readable_docx(main_file: File) -> AsyncIterator[str]:
    """Yield a path python-docx can open for the main file.

    A Word 2007+ file is yielded as is. A Word 97 binary is converted with the
    same LibreOffice step ingestion uses, in a temporary directory removed on
    exit.
    """
    async with get_storage().local_copy(main_file.file_path) as path:
        if not needs_libreoffice(path, main_file.file_type):
            yield path
            return
        with tempfile.TemporaryDirectory(prefix="legacy-doc-") as workdir:
            yield await docx_preprocessor.convert_doc_to_docx(path, workdir)
