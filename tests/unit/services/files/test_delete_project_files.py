"""Unit tests for delete_project_files service function."""

import uuid
from unittest.mock import MagicMock, patch

import pytest

from lib.services.files.service import delete_project_files
from tests.memory_storage import MemoryStorage


def _make_file(
    file_path: str,
    original_file_path: str | None = None,
    file_id: uuid.UUID | None = None,
    parent_file_id: uuid.UUID | None = None,
) -> MagicMock:
    file = MagicMock()
    file.id = file_id or uuid.uuid4()
    file.file_path = file_path
    file.original_file_path = original_file_path
    file.parent_file_id = parent_file_id
    return file


class _FakeSession:
    def __init__(self, files: list):
        self._files = files
        self.deleted: list = []
        self.committed = False

    async def execute(self, _stmt):
        result = MagicMock()
        scalars = MagicMock()
        scalars.all.return_value = self._files
        result.scalars.return_value = scalars
        return result

    async def delete(self, obj):
        self.deleted.append(obj)

    async def commit(self):
        self.committed = True

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass


def _patch_shared(*shared: str):
    """Paths other rows, outside these tests' project, still reference."""

    async def is_path_shared(_session, path, _file_id) -> bool:
        return path in shared

    return patch("lib.services.files.service.is_path_shared", new=is_path_shared)


def _patch_session(session: _FakeSession):
    return patch(
        "lib.services.files.service.get_async_db_session", return_value=session
    )


@pytest.mark.asyncio
async def test_returns_zero_when_project_has_no_files():
    session = _FakeSession(files=[])

    with _patch_session(session):
        count = await delete_project_files(uuid.uuid4())

    assert count == 0
    assert session.deleted == []
    assert session.committed


@pytest.mark.asyncio
async def test_deletes_all_files_when_no_target_ids(storage: MemoryStorage):
    f1 = _make_file(storage.put("a.pdf"))
    f2 = _make_file(storage.put("b.pdf"))
    session = _FakeSession(files=[f1, f2])

    with _patch_session(session), _patch_shared():
        count = await delete_project_files(uuid.uuid4())

    assert count == 2
    assert session.deleted == [f1, f2]
    assert storage.files == {}


@pytest.mark.asyncio
async def test_only_deletes_files_matching_target_ids(storage: MemoryStorage):
    keep = _make_file(storage.put("keep.pdf"))
    drop = _make_file(storage.put("drop.pdf"))
    session = _FakeSession(files=[keep, drop])

    with _patch_session(session), _patch_shared():
        count = await delete_project_files(uuid.uuid4(), target_file_ids=[str(drop.id)])

    assert count == 1
    assert session.deleted == [drop]
    assert list(storage.files) == [keep.file_path]


@pytest.mark.asyncio
async def test_keeps_stored_files_other_rows_share(storage: MemoryStorage):
    shared = _make_file(storage.put("shared.pdf"))
    session = _FakeSession(files=[shared])

    with _patch_session(session), _patch_shared(shared.file_path):
        count = await delete_project_files(uuid.uuid4())

    assert count == 1
    assert session.deleted == [shared]
    assert list(storage.files) == [shared.file_path]


@pytest.mark.asyncio
async def test_deletes_both_file_path_and_original_file_path(storage: MemoryStorage):
    f = _make_file(
        storage.put("converted.md"), original_file_path=storage.put("original.docx")
    )
    session = _FakeSession(files=[f])

    with _patch_session(session), _patch_shared():
        count = await delete_project_files(uuid.uuid4())

    assert count == 1
    assert storage.files == {}


@pytest.mark.asyncio
async def test_a_file_that_cannot_be_deleted_does_not_stop_the_others(
    storage: MemoryStorage,
):
    outside = _make_file("/etc/passwd")
    gone = _make_file("gone.pdf")
    stored = _make_file(storage.put("a.pdf"))
    session = _FakeSession(files=[outside, gone, stored])

    with _patch_session(session), _patch_shared():
        count = await delete_project_files(uuid.uuid4())

    assert count == 3
    assert storage.files == {}


@pytest.mark.asyncio
async def test_stored_files_survive_a_failed_commit(storage: MemoryStorage):
    """The rows come back, and must still find their files."""
    f = _make_file(storage.put("a.pdf"))
    session = _FakeSession(files=[f])

    async def failing_commit():
        raise RuntimeError("constraint violation")

    session.commit = failing_commit  # type: ignore[method-assign]

    with _patch_session(session), _patch_shared(), pytest.raises(RuntimeError):
        await delete_project_files(uuid.uuid4())

    assert list(storage.files) == [f.file_path]


@pytest.mark.asyncio
async def test_accepts_project_id_as_string():
    session = _FakeSession(files=[])
    project_id = str(uuid.uuid4())

    with _patch_session(session):
        count = await delete_project_files(project_id)

    assert count == 0


@pytest.mark.asyncio
async def test_targeted_delete_includes_extracted_image_children(
    storage: MemoryStorage,
):
    """Deleting a document by id must also delete its extracted images —
    their rows would go via the FK cascade, but their stored files would leak."""
    parent = _make_file(storage.put("main.docx"))
    child = _make_file(
        storage.put("extracted_images/fig.png"), parent_file_id=parent.id
    )
    unrelated = _make_file(storage.put("other.pdf"))
    session = _FakeSession(files=[parent, child, unrelated])

    with _patch_session(session), _patch_shared():
        count = await delete_project_files(
            uuid.uuid4(), target_file_ids=[str(parent.id)]
        )

    assert count == 2
    # Children are deleted before their parent so the FK cascade never races
    # the ORM.
    assert session.deleted == [child, parent]
    assert list(storage.files) == [unrelated.file_path]


@pytest.mark.asyncio
async def test_shared_extracted_image_file_is_kept(storage: MemoryStorage):
    """The same figure extracted from two revisions shares one stored file; it
    must survive the deletion of one of the parents."""
    parent = _make_file(storage.put("main.docx"))
    child = _make_file(
        storage.put("extracted_images/shared.png"), parent_file_id=parent.id
    )
    session = _FakeSession(files=[parent, child])

    with _patch_session(session), _patch_shared(child.file_path):
        count = await delete_project_files(
            uuid.uuid4(), target_file_ids=[str(parent.id)]
        )

    assert count == 2
    assert list(storage.files) == [child.file_path]
