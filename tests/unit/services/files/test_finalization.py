"""A finished upload reaches storage whole or not at all."""

import errno
import os
import shutil
from pathlib import Path

import pytest

from lib.services.files.finalization import _move_into_storage


@pytest.fixture
def other_file_system(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make renames out of ``tus/`` fail as they do across file systems."""
    rename = os.rename

    def refuse(src: str, dst: str) -> None:
        if Path(src).parent.name == "tus":
            raise OSError(errno.EXDEV, "Invalid cross-device link")
        rename(src, dst)

    monkeypatch.setattr(os, "rename", refuse)


@pytest.fixture
def upload(tmp_path: Path) -> Path:
    (tmp_path / "tus").mkdir()
    (tmp_path / "uploads").mkdir()
    source = tmp_path / "tus" / "upload"
    source.write_bytes(b"document")
    return source


def test_an_upload_moves_to_its_permanent_path(upload: Path, tmp_path: Path) -> None:
    permanent = tmp_path / "uploads" / "hash.pdf"

    _move_into_storage(str(upload), str(permanent))

    assert permanent.read_bytes() == b"document"
    assert not upload.exists()


@pytest.mark.usefixtures("other_file_system")
def test_an_upload_moves_from_another_file_system(upload: Path, tmp_path: Path) -> None:
    permanent = tmp_path / "uploads" / "hash.pdf"

    _move_into_storage(str(upload), str(permanent))

    assert list(permanent.parent.iterdir()) == [permanent]
    assert permanent.read_bytes() == b"document"
    assert not upload.exists()


def test_a_copy_cut_short_leaves_nothing_in_storage(
    upload: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    permanent = tmp_path / "uploads" / "hash.pdf"

    def cut_short(src: str, dst: str) -> None:
        assert Path(dst) != permanent
        Path(dst).write_bytes(b"docu")
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(shutil, "move", cut_short)
    with pytest.raises(OSError, match="No space left"):
        _move_into_storage(str(upload), str(permanent))

    assert list(permanent.parent.iterdir()) == []
    assert upload.read_bytes() == b"document"
