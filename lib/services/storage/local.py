"""Stored files in a folder on this machine, or on a file system mounted here."""

import asyncio
import errno
import os
import shutil
import uuid
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi.responses import FileResponse

from lib.services.storage.base import (
    OutsideStorageError,
    StoredFile,
    content_key,
    hash_content,
    hash_file,
)


class LocalStorage:
    """Files in ``root``. A saved file's path is ``root`` joined to its key."""

    def __init__(self, root: str) -> None:
        self.root = root

    async def prepare(self) -> None:
        os.makedirs(self.root, exist_ok=True)

    def key(self, path: str) -> str:
        return os.path.relpath(self._resolve(path), os.path.abspath(self.root))

    async def save(
        self, content: bytes, extension: str, folder: str = ""
    ) -> StoredFile:
        def store() -> StoredFile:
            stored = self._stored(
                hash_content(content), len(content), extension, folder
            )
            if not os.path.exists(stored.path):
                _write_whole(
                    stored.path, lambda partial: Path(partial).write_bytes(content)
                )
            return stored

        return await asyncio.to_thread(store)

    async def save_file(
        self, source: str, extension: str, folder: str = ""
    ) -> StoredFile:
        def store() -> StoredFile:
            stored = self._stored(
                hash_file(source), os.path.getsize(source), extension, folder
            )
            if not os.path.exists(stored.path):
                _move_whole(source, stored.path)
            _discard(source)
            return stored

        return await asyncio.to_thread(store)

    async def read(self, path: str, limit: int | None = None) -> bytes:
        resolved = self._resolve(path)

        def read() -> bytes:
            with open(resolved, "rb") as file:
                return file.read(-1 if limit is None else limit)

        return await asyncio.to_thread(read)

    async def exists(self, path: str) -> bool:
        return await asyncio.to_thread(os.path.isfile, self._resolve(path))

    async def size(self, path: str) -> int:
        return await asyncio.to_thread(os.path.getsize, self._resolve(path))

    async def delete(self, path: str) -> None:
        resolved = Path(self._resolve(path))
        await asyncio.to_thread(resolved.unlink, missing_ok=True)

    async def download_response(
        self,
        path: str,
        *,
        media_type: str,
        filename: str,
        inline: bool = False,
        headers: dict[str, str] | None = None,
    ) -> FileResponse:
        return FileResponse(
            path=await self._existing(path),
            media_type=media_type,
            filename=filename,
            content_disposition_type="inline" if inline else "attachment",
            headers=headers,
        )

    @asynccontextmanager
    async def local_copy(self, path: str) -> AsyncIterator[str]:
        yield await self._existing(path)

    def _stored(
        self, content_hash: str, size: int, extension: str, folder: str
    ) -> StoredFile:
        path = os.path.join(self.root, content_key(content_hash, extension, folder))
        return StoredFile(path=path, content_hash=content_hash, size=size)

    def _resolve(self, path: str) -> str:
        return resolve_path(self.root, path)

    async def _existing(self, path: str) -> str:
        resolved = self._resolve(path)
        if not await asyncio.to_thread(os.path.isfile, resolved):
            raise FileNotFoundError(
                errno.ENOENT, "File is missing from storage", resolved
            )
        return resolved


def resolve_path(root: str, path: str) -> str:
    """Where the stored file ``path`` is on disk, whichever way it is spelled.

    Rows hold the path ``root`` had when they were written, so a relative one is
    read from the working directory first, and as a key otherwise.
    """
    root = os.path.abspath(root)
    for candidate in (os.path.abspath(path), os.path.abspath(f"{root}/{path}")):
        if candidate != root and Path(candidate).is_relative_to(root):
            return candidate
        if os.path.isabs(path):
            break
    raise OutsideStorageError(f"Not a path in the storage: {path}")


def _write_whole(destination: str, write: Callable[[str], object]) -> None:
    """Have ``write`` fill a temporary file, then rename it to ``destination``.

    Written in place, a file cut short would stay under its hash, and later uploads
    of the same content would reuse it. The temporary file is in the same folder
    because only a rename within one file system is atomic.
    """
    folder = os.path.dirname(destination)
    os.makedirs(folder, exist_ok=True)
    partial = os.path.join(folder, f".{uuid.uuid4().hex}.partial")
    try:
        write(partial)
        os.replace(partial, destination)
    except BaseException:
        Path(partial).unlink(missing_ok=True)
        raise


def _move_whole(source: str, destination: str) -> None:
    os.makedirs(os.path.dirname(destination), exist_ok=True)
    try:
        os.replace(source, destination)
    except OSError as error:
        if error.errno != errno.EXDEV:
            raise
        # Another file system: a rename can't cross over, so copy it.
        _write_whole(destination, lambda partial: shutil.copyfile(source, partial))


def _discard(source: str) -> None:
    """Remove what is left of a file already stored; failing to is no reason to fail."""
    try:
        Path(source).unlink(missing_ok=True)
    except OSError:
        pass
