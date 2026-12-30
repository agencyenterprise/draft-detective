"""A FileDocument is identified by its content, not by where the file is stored."""

import os
import uuid
from pathlib import Path

import pytest
from xxhash import xxh128

from lib.config.env import config
from lib.models.file import File, FileRole
from lib.services.files.document import FileDocument
from lib.services.files.service import load_file_document
from lib.services.vector_store import get_collection_id

HASH = xxh128(b"content").hexdigest()


def _stored_file(file_name: str, stored_extension: str, **overrides: object) -> File:
    values = {
        "id": uuid.uuid4(),
        "project_id": uuid.uuid4(),
        "file_name": file_name,
        "file_path": os.path.join(
            config.FILE_UPLOADS_MOUNT_PATH, HASH + stored_extension
        ),
        "file_type": "application/pdf",
        "file_size": 7,
        "content_hash": HASH,
        "role": FileRole.SUPPORT,
        "markdown": "content",
        **overrides,
    }
    return File(**values)


def _document(file_path: str, content_hash: str | None) -> FileDocument:
    return FileDocument(
        file_id=str(uuid.uuid4()),
        file_name="report.pdf",
        file_path=file_path,
        file_type="application/pdf",
        markdown="",
        markdown_token_count=0,
        content_hash=content_hash,
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("file_name", "stored_extension"),
    [
        ("report.pdf", ".pdf"),
        ("REPORT.PDF", ".PDF"),
        ("report.v2.docx", ".docx"),
        ("README", ""),
        # Early uploads converted a .docx to PDF: named .docx, stored as .pdf.
        ("report.docx", ".pdf"),
    ],
)
async def test_collection_name_of_a_stored_file_is_unchanged(
    file_name: str, stored_extension: str
) -> None:
    file = _stored_file(file_name, stored_extension)

    document = await load_file_document(file)

    # How the name was built when it came from the path. Embeddings are stored
    # under it, so a different name would orphan them and embed the file again.
    name_from_path = f"doc_chunks_{os.path.basename(file.file_path)}"
    assert document.content_key is not None
    assert get_collection_id(document.content_key) == name_from_path


@pytest.mark.asyncio
async def test_a_file_loaded_without_markdown_carries_its_content_hash(
    tmp_path: Path,
) -> None:
    path = tmp_path / f"{HASH}.pdf"
    path.write_bytes(b"content")
    file = _stored_file("report.pdf", ".pdf", file_path=str(path), markdown=None)

    document = await load_file_document(file)

    assert document.content_hash == HASH


def test_same_content_is_equal_wherever_it_is_stored() -> None:
    local = _document(f"/uploads/{HASH}.pdf", HASH)
    moved = _document(f"s3://bucket/files/{HASH}.pdf", HASH)

    assert local == moved
    assert len({local, moved}) == 1
    assert local.content_key == moved.content_key


def test_different_content_or_stored_format_is_not_equal() -> None:
    document = _document(f"/uploads/{HASH}.pdf", HASH)

    assert document != _document("/uploads/other.pdf", "other")
    assert document != _document(f"/uploads/{HASH}.docx", HASH)


def test_documents_without_a_content_hash_compare_by_path() -> None:
    document = _document("/uploads/a.pdf", None)

    assert document.content_key is None
    assert document == _document("/uploads/a.pdf", None)
    assert document != _document("/uploads/b.pdf", None)
