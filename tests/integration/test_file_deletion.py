"""A stored file goes with the last row that names it."""

import uuid
from collections.abc import AsyncIterator

import pytest
import pytest_asyncio

from lib.config.database import get_async_db_session
from lib.models.file import File, FileRole
from lib.services import conversations
from lib.services.files.deletion import delete_unreferenced_files
from lib.services.microsoft.word import chat_threads
from lib.services.microsoft.word.handoffs import Account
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
