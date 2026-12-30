"""An upload is stored and recorded the same way whether it arrives inline or on disk."""

import uuid
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from xxhash import xxh128

from lib.models.file import FileRole
from lib.services.files.finalization import finalize_file
from tests.memory_storage import MemoryStorage

PDF = b"%PDF-1.7\n%a document"


async def _record_of(source: bytes | Path, filename: str) -> dict[str, Any]:
    """What ``finalize_file`` puts in the file's row."""
    create = AsyncMock()
    with patch("lib.services.files.finalization.create_file_record", create):
        await finalize_file(
            source,
            filename=filename,
            project_id=uuid.uuid4(),
            user_id=uuid.uuid4(),
            role=FileRole.SUPPORT,
        )
    assert create.await_args is not None
    return dict(create.await_args.kwargs)


@pytest.mark.asyncio
async def test_an_upload_on_disk_is_moved_to_storage(
    tmp_path: Path, storage: MemoryStorage
) -> None:
    upload = tmp_path / "upload"
    upload.write_bytes(PDF)

    record = await _record_of(upload, "Report.PDF")

    assert storage.files == {record["file_path"]: PDF}
    assert record["file_path"].endswith(f"/{xxh128(PDF).hexdigest()}.PDF")
    assert record["content_hash"] == xxh128(PDF).hexdigest()
    assert record["file_type"] == "application/pdf"
    assert record["file_size"] == len(PDF)
    assert not upload.exists()


@pytest.mark.asyncio
@pytest.mark.parametrize("content", [PDF, b"", b"# Title\n\nText."])
async def test_inline_and_on_disk_uploads_get_the_same_record(
    tmp_path: Path, content: bytes
) -> None:
    upload = tmp_path / "upload"
    upload.write_bytes(content)

    inline, on_disk = (
        await _record_of(content, "a.md"),
        await _record_of(upload, "a.md"),
    )

    ids = {"project_id", "uploaded_by"}
    assert {k: v for k, v in inline.items() if k not in ids} == {
        k: v for k, v in on_disk.items() if k not in ids
    }


@pytest.mark.asyncio
async def test_a_file_name_with_a_folder_is_refused(storage: MemoryStorage) -> None:
    with pytest.raises(ValueError, match="path separators"):
        await _record_of(PDF, "../a.pdf")

    assert storage.files == {}
