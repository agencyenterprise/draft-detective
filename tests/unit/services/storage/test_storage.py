"""What every storage does, checked on each one."""

import os
from pathlib import Path

import pytest
from fastapi import FastAPI, Response
from fastapi.testclient import TestClient
from xxhash import xxh128

from lib.services.storage.base import OutsideStorageError, Storage
from lib.services.storage.local import LocalStorage
from tests.memory_storage import MemoryStorage

CONTENT = b"%PDF-1.7 a document"
HASH = xxh128(CONTENT).hexdigest()


@pytest.fixture(params=["local", "memory"])
def store(request: pytest.FixtureRequest, tmp_path: Path) -> Storage:
    if request.param == "memory":
        return MemoryStorage()
    return LocalStorage(str(tmp_path / "uploads"))


@pytest.fixture
def upload(tmp_path: Path) -> Path:
    path = tmp_path / "upload"
    path.write_bytes(CONTENT)
    return path


@pytest.mark.asyncio
async def test_a_file_is_stored_under_its_hash_and_extension(store: Storage) -> None:
    stored = await store.save(CONTENT, ".PDF")

    assert (stored.content_hash, stored.size) == (HASH, len(CONTENT))
    assert os.path.basename(stored.path) == f"{HASH}.PDF"
    assert await store.read(stored.path) == CONTENT
    assert await store.size(stored.path) == len(CONTENT)
    assert await store.exists(stored.path)


@pytest.mark.asyncio
async def test_a_path_and_a_key_name_the_same_file(store: Storage) -> None:
    stored = await store.save(CONTENT, ".png", folder="extracted_images")

    assert await store.read(f"extracted_images/{HASH}.png") == CONTENT
    assert stored.path.endswith(f"/extracted_images/{HASH}.png")
    assert store.key(stored.path) == f"extracted_images/{HASH}.png"
    assert store.key(f"extracted_images/{HASH}.png") == f"extracted_images/{HASH}.png"


@pytest.mark.asyncio
@pytest.mark.parametrize("already_stored", [False, True])
async def test_saving_a_file_takes_it(
    store: Storage, upload: Path, already_stored: bool
) -> None:
    if already_stored:
        await store.save(CONTENT, ".pdf")

    stored = await store.save_file(str(upload), ".pdf")

    assert stored == await store.save(CONTENT, ".pdf")
    assert await store.read(stored.path) == CONTENT
    assert not upload.exists()


@pytest.mark.asyncio
async def test_read_stops_at_the_limit(store: Storage) -> None:
    stored = await store.save(CONTENT, ".pdf")

    assert await store.read(stored.path, limit=4) == b"%PDF"


@pytest.mark.asyncio
async def test_a_deleted_file_is_gone_and_deleting_it_again_is_fine(
    store: Storage,
) -> None:
    stored = await store.save(CONTENT, ".pdf")

    await store.delete(stored.path)
    await store.delete(stored.path)

    assert not await store.exists(stored.path)


@pytest.mark.asyncio
async def test_a_missing_file_is_reported_as_missing(store: Storage) -> None:
    with pytest.raises(FileNotFoundError):
        await store.read("gone.pdf")
    with pytest.raises(FileNotFoundError):
        await store.size("gone.pdf")
    with pytest.raises(FileNotFoundError):
        await store.download_response("gone.pdf", media_type="a/b", filename="a")
    with pytest.raises(FileNotFoundError):
        async with store.local_copy("gone.pdf"):
            pass


@pytest.mark.asyncio
@pytest.mark.parametrize("path", ["/etc/passwd", "../secret.pdf", "a/../../b.pdf", ""])
async def test_a_path_that_leads_out_is_refused(store: Storage, path: str) -> None:
    with pytest.raises(OutsideStorageError):
        store.key(path)
    with pytest.raises(OutsideStorageError):
        await store.read(path)
    with pytest.raises(OutsideStorageError):
        await store.exists(path)
    with pytest.raises(OutsideStorageError):
        await store.delete(path)
    with pytest.raises(OutsideStorageError):
        await store.download_response(path, media_type="a/b", filename="a")
    with pytest.raises(OutsideStorageError):
        async with store.local_copy(path):
            pass


@pytest.mark.asyncio
async def test_a_local_copy_keeps_the_stored_name(store: Storage) -> None:
    stored = await store.save(CONTENT, ".PDF")

    async with store.local_copy(stored.path) as path:
        assert os.path.basename(path) == f"{HASH}.PDF"
        assert Path(path).read_bytes() == CONTENT

    assert await store.exists(stored.path)


@pytest.mark.parametrize("inline", [True, False])
def test_a_download_carries_the_file_and_its_name(store: Storage, inline: bool) -> None:
    app = FastAPI()

    @app.get("/file")
    async def route() -> Response:
        stored = await store.save(CONTENT, ".pdf")
        return await store.download_response(
            stored.path,
            media_type="application/pdf",
            filename="Relatório.pdf",
            inline=inline,
            headers={"X-Extra": "1"},
        )

    response = TestClient(app).get("/file")

    assert response.content == CONTENT
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["x-extra"] == "1"
    assert response.headers["content-disposition"] == (
        f"{'inline' if inline else 'attachment'}; filename*=utf-8''Relat%C3%B3rio.pdf"
    )
