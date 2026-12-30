"""Unit tests for the single-file download endpoint."""

import uuid
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException, Response

from lib.api.routers.files import download_file
from lib.models.file import File, FileRole
from tests.memory_storage import MemoryStorage


def _file(path: str, file_name: str, file_type: str = "application/pdf") -> File:
    return File(
        id=uuid.uuid4(),
        project_id=uuid.uuid4(),
        file_name=file_name,
        file_path=path,
        file_type=file_type,
        file_size=1,
        content_hash="abc123",
        role=FileRole.MAIN,
        uploaded_by=uuid.uuid4(),
    )


async def _download(file: File) -> Response:
    with patch(
        "lib.api.routers.files.check_file_access_by_share_token",
        AsyncMock(return_value=file),
    ):
        return await download_file(str(file.id), share_token="token", current_user=None)


@pytest.mark.asyncio
async def test_download_is_named_after_the_upload(storage: MemoryStorage):
    """The browser saves the file under its uploaded name, not its id, and a PDF
    still opens in the tab rather than downloading."""
    file = _file(storage.put("stored.pdf", b"%PDF-1.4"), "Relatório final.pdf")

    response = await _download(file)

    assert response.body == b"%PDF-1.4"
    assert response.headers["content-disposition"] == (
        "inline; filename*=utf-8''Relat%C3%B3rio%20final.pdf"
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "file_type",
    ["text/html", "image/svg+xml", "application/xhtml+xml", "text/xml"],
)
async def test_active_content_downloads_instead_of_rendering(
    storage: MemoryStorage, file_type: str
):
    """A file the browser would run script from never renders inline.

    Its type comes from its bytes (libmagic on upload, the document for an
    extracted image, the remote server for a downloaded reference), so a
    markdown upload that opens with ``<script>`` is stored as text/html. Shown
    inline through the app's same-origin download route, its script would run
    with the viewer's session.
    """
    stored = storage.put("stored.md", b"<script>fetch('/api/auth/session')</script>")

    response = await _download(_file(stored, "notes.md", file_type))

    assert response.headers["content-disposition"].startswith("attachment;")
    assert response.headers["x-content-type-options"] == "nosniff"


@pytest.mark.asyncio
@pytest.mark.parametrize("file_type", ["image/png", "image/jpeg", "text/plain"])
async def test_passive_content_still_opens_in_the_tab(
    storage: MemoryStorage, file_type: str
):
    response = await _download(_file(storage.put("stored.bin"), "figure", file_type))

    assert response.headers["content-disposition"].startswith("inline;")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("path", "status_code"), [("/etc/passwd", 400), ("gone.pdf", 404)]
)
async def test_a_path_outside_storage_or_without_a_file_is_refused(
    path: str, status_code: int
):
    with pytest.raises(HTTPException) as refused:
        await _download(_file(path, "a.pdf"))

    assert refused.value.status_code == status_code
    assert path not in refused.value.detail
