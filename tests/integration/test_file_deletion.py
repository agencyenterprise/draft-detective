"""A stored file goes with the last row that names it."""

import uuid
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
import pytest_asyncio

from lib.config.database import get_async_db_session
from lib.models.file import File, FileRole
from lib.services import conversations
from lib.services.files.deletion import delete_unreferenced_files
from lib.services.microsoft.word import chat_threads
from lib.services.microsoft.word.handoffs import Account
from lib.services.storage import current
from lib.services.storage.local import LocalStorage
from tests.memory_storage import MemoryStorage


@pytest_asyncio.fixture
async def conversation_id() -> AsyncIterator[uuid.UUID]:
    account = Account(oid=f"oid-{uuid.uuid4()}", tid="tid-contoso")
    thread = await chat_threads.start(account, "https://example.com/Draft.docx", None)
    yield thread.id
    async with get_async_db_session() as session:
        await conversations.remove(session, thread.id)
        await session.commit()


async def _add_row(
    owner: uuid.UUID, path: str, original_path: str | None = None
) -> None:
    async with get_async_db_session() as session:
        session.add(
            File(
                conversation_id=owner,
                file_name="figure.png",
                file_path=path,
                original_file_path=original_path,
                file_type="image/png",
                file_size=1,
                content_hash="hash",
                role=FileRole.EXTRACTED_IMAGE,
            )
        )
        await session.commit()


@pytest.mark.asyncio
async def test_only_files_no_row_names_are_deleted(
    conversation_id: uuid.UUID, storage: MemoryStorage
) -> None:
    named, original, unused = (storage.put(f"{uuid.uuid4()}.png") for _ in range(3))
    await _add_row(conversation_id, named, original)

    await delete_unreferenced_files([named, original, unused, unused])

    assert set(storage.files) == {named, original}


@pytest.mark.asyncio
@pytest.mark.parametrize("column", ["file_path", "original_file_path"])
@pytest.mark.parametrize("kept", ["absolute", "relative", "key", "unnormalized"])
@pytest.mark.parametrize("deleted", ["absolute", "relative", "key", "unnormalized"])
async def test_a_row_keeps_its_file_however_it_spells_the_path(
    conversation_id: uuid.UUID,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    column: str,
    kept: str,
    deleted: str,
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(current, "_storage", LocalStorage(str(tmp_path / "uploads")))
    name = f"{uuid.uuid4()}.png"
    stored = tmp_path / "uploads" / "extracted_images" / name
    stored.parent.mkdir(parents=True)
    stored.write_bytes(b"figure")
    spellings = {
        "absolute": str(stored),
        "relative": f"uploads/extracted_images/{name}",
        "key": f"extracted_images/{name}",
        "unnormalized": f"{stored}/.",
    }
    if column == "file_path":
        await _add_row(conversation_id, spellings[kept])
    else:
        await _add_row(conversation_id, f"{uuid.uuid4()}.pdf", spellings[kept])

    await delete_unreferenced_files([spellings[deleted]])

    assert stored.exists()


@pytest.mark.asyncio
async def test_a_row_naming_another_file_keeps_nothing(
    conversation_id: uuid.UUID, storage: MemoryStorage
) -> None:
    """The same name in another folder, or outside the storage, is another file."""
    name = f"{uuid.uuid4()}.png"
    unused = storage.put(name)
    await _add_row(conversation_id, f"extracted_images/{name}", f"/elsewhere/{name}")

    await delete_unreferenced_files([unused])

    assert storage.files == {}
