"""Files on disk are whole or absent, and rows find them however they spell the path."""

import errno
import os
import shutil
from pathlib import Path

import pytest

from lib.services.storage.base import OutsideStorageError
from lib.services.storage.local import LocalStorage

CONTENT = b"document"


@pytest.fixture
def root(tmp_path: Path) -> Path:
    return tmp_path / "uploads"


@pytest.fixture
def upload(tmp_path: Path) -> Path:
    path = tmp_path / "tus" / "upload"
    path.parent.mkdir()
    path.write_bytes(CONTENT)
    return path


@pytest.fixture
def other_file_system(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make renames out of ``tus/`` fail as they do across file systems."""
    replace = os.replace

    def refuse(src: str, dst: str) -> None:
        if Path(src).parent.name == "tus":
            raise OSError(errno.EXDEV, "Invalid cross-device link")
        replace(src, dst)

    monkeypatch.setattr(os, "replace", refuse)


@pytest.mark.asyncio
@pytest.mark.usefixtures("other_file_system")
async def test_an_upload_moves_from_another_file_system(
    root: Path, upload: Path
) -> None:
    stored = await LocalStorage(str(root)).save_file(str(upload), ".pdf")

    assert list(root.iterdir()) == [Path(stored.path)]
    assert Path(stored.path).read_bytes() == CONTENT
    assert not upload.exists()


@pytest.mark.asyncio
@pytest.mark.usefixtures("other_file_system")
async def test_a_copy_cut_short_leaves_nothing_in_storage(
    root: Path, upload: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def cut_short(src: str, dst: str) -> None:
        Path(dst).write_bytes(CONTENT[:4])
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(shutil, "copyfile", cut_short)
    with pytest.raises(OSError, match="No space left"):
        await LocalStorage(str(root)).save_file(str(upload), ".pdf")

    assert list(root.iterdir()) == []
    assert upload.read_bytes() == CONTENT


@pytest.mark.asyncio
async def test_a_write_cut_short_leaves_nothing_in_storage(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def cut_short(self: Path, content: bytes) -> None:
        with open(self, "wb") as file:
            file.write(content[:4])
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(Path, "write_bytes", cut_short)
    with pytest.raises(OSError, match="No space left"):
        await LocalStorage(str(root)).save(CONTENT, ".pdf")

    assert list(root.iterdir()) == []


@pytest.mark.asyncio
async def test_a_file_already_stored_is_not_written_again(
    root: Path, upload: Path
) -> None:
    storage = LocalStorage(str(root))
    first = Path((await storage.save(CONTENT, ".pdf")).path)
    inode = first.stat().st_ino

    await storage.save(CONTENT, ".pdf")
    await storage.save_file(str(upload), ".pdf")

    # Readers may be serving it.
    assert first.stat().st_ino == inode


@pytest.mark.asyncio
@pytest.mark.parametrize("mount_is_relative", [True, False])
async def test_rows_find_their_file_however_they_spell_the_path(
    root: Path, monkeypatch: pytest.MonkeyPatch, mount_is_relative: bool
) -> None:
    monkeypatch.chdir(root.parent)
    storage = LocalStorage("uploads" if mount_is_relative else str(root))
    stored = await storage.save(CONTENT, ".pdf")
    name = os.path.basename(stored.path)

    assert stored.path == (f"uploads/{name}" if mount_is_relative else str(root / name))
    for path in (f"uploads/{name}", str(root / name), name):
        assert await storage.read(path) == CONTENT
        assert storage.key(path) == name


@pytest.mark.asyncio
async def test_a_folder_that_shares_the_prefix_is_outside(root: Path) -> None:
    sibling = root.parent / "uploads-old" / "h1.pdf"
    sibling.parent.mkdir()
    sibling.write_bytes(CONTENT)

    with pytest.raises(OutsideStorageError):
        await LocalStorage(str(root)).read(str(sibling))
