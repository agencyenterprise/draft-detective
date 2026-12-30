"""Which main files the export reads through LibreOffice, and where it does."""

import uuid
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest

from lib.models.file import File, FileRole
from lib.services.docx.legacy_doc import needs_libreoffice, readable_docx
from tests.memory_storage import MemoryStorage

MODULE = "lib.services.docx.legacy_doc"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
DOC_MIME = "application/msword"
OLE_HEADER = bytes.fromhex("d0cf11e0a1b11ae1") + b"\0" * 504
ZIP_HEADER = b"PK\x03\x04" + b"\0" * 26


@pytest.mark.parametrize(
    ("name", "content", "file_type", "expected"),
    [
        pytest.param("a.docx", ZIP_HEADER, DOCX_MIME, False, id="word-2007"),
        # Ingestion copies these to .docx rather than converting them.
        pytest.param("a.doc", ZIP_HEADER, DOCX_MIME, False, id="word-2007-named-doc"),
        # Even when the content is OOXML: ingestion went through LibreOffice for
        # it, so the issues' line numbers come from that conversion.
        pytest.param("a.doc", ZIP_HEADER, DOC_MIME, True, id="labelled-msword"),
        pytest.param(
            "a.doc", OLE_HEADER, "application/octet-stream", True, id="word-97-binary"
        ),
    ],
)
def test_needs_libreoffice(
    tmp_path: Path, name: str, content: bytes, file_type: str, expected: bool
) -> None:
    path = tmp_path / name
    path.write_bytes(content)

    assert needs_libreoffice(str(path), file_type) is expected


def _main_file(path: str, file_type: str) -> File:
    return File(
        id=uuid.uuid4(),
        file_path=path,
        file_name="main",
        file_type=file_type,
        file_size=1,
        content_hash="hash",
        role=FileRole.MAIN,
        created_at=datetime.now(UTC),
    )


@pytest.mark.asyncio
async def test_a_word_2007_file_is_yielded_untouched(storage: MemoryStorage) -> None:
    main = _main_file(storage.put("a.docx", ZIP_HEADER), DOCX_MIME)
    convert = AsyncMock()
    with patch(f"{MODULE}.docx_preprocessor.convert_doc_to_docx", convert):
        async with readable_docx(main) as path:
            assert Path(path).name == "a.docx"
            assert Path(path).read_bytes() == ZIP_HEADER
    convert.assert_not_awaited()


@pytest.mark.asyncio
async def test_a_binary_is_converted_in_a_scratch_folder_that_is_cleaned_up(
    storage: MemoryStorage,
) -> None:
    main = _main_file(storage.put("c472.doc", OLE_HEADER), DOC_MIME)

    async def convert(source: str, scratch_dir: str) -> str:
        assert Path(source).read_bytes() == OLE_HEADER
        assert Path(scratch_dir) != Path(source).parent
        converted = Path(scratch_dir) / "c472.docx"
        converted.write_bytes(ZIP_HEADER)
        return str(converted)

    with patch(f"{MODULE}.docx_preprocessor.convert_doc_to_docx", convert):
        async with readable_docx(main) as path:
            assert Path(path).read_bytes() == ZIP_HEADER

    assert not Path(path).parent.exists()
