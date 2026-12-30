"""Stored files kept in memory: what unit tests run on.

Its paths exist on no disk, so code that opens a stored path itself, instead of
going through the storage, fails in a unit test.
"""

import errno
import os
import posixpath
import tempfile
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Response
from fastapi.responses import FileResponse

from lib.services.storage.base import (
    OutsideStorageError,
    StoredFile,
    content_key,
    hash_content,
)

ROOT = "/in-memory-storage"


class MemoryStorage:
    def __init__(self) -> None:
        self.files: dict[str, bytes] = {}

    def put(self, key: str, content: bytes = b"content") -> str:
        """Hold a file under a name of the test's choosing; returns its path."""
        path = self._resolve(key)
        self.files[path] = content
        return path

    async def prepare(self) -> None:
        pass

    def key(self, path: str) -> str:
        return posixpath.relpath(self._resolve(path), ROOT)

    async def save(
        self, content: bytes, extension: str, folder: str = ""
    ) -> StoredFile:
        content_hash = hash_content(content)
        path = self.put(content_key(content_hash, extension, folder), content)
        return StoredFile(path=path, content_hash=content_hash, size=len(content))

    async def save_file(
        self, source: str, extension: str, folder: str = ""
    ) -> StoredFile:
        stored = await self.save(Path(source).read_bytes(), extension, folder)
        os.remove(source)
        return stored

    async def read(self, path: str, limit: int | None = None) -> bytes:
        return self._content(path)[:limit]

    async def exists(self, path: str) -> bool:
        return self._resolve(path) in self.files

    async def size(self, path: str) -> int:
        return len(self._content(path))

    async def delete(self, path: str) -> None:
        self.files.pop(self._resolve(path), None)

    async def download_response(
        self,
        path: str,
        *,
        media_type: str,
        filename: str,
        inline: bool = False,
        headers: dict[str, str] | None = None,
    ) -> Response:
        content = self._content(path)
        # Built for its header only, which names the file the way clients expect.
        named = FileResponse(
            path,
            filename=filename,
            content_disposition_type="inline" if inline else "attachment",
        )
        disposition = {"content-disposition": named.headers["content-disposition"]}
        return Response(
            content, media_type=media_type, headers=disposition | (headers or {})
        )

    @asynccontextmanager
    async def local_copy(self, path: str) -> AsyncIterator[str]:
        content = self._content(path)
        with tempfile.TemporaryDirectory(prefix="memory-storage-") as folder:
            copy = Path(folder) / posixpath.basename(path)
            copy.write_bytes(content)
            yield str(copy)

    def _resolve(self, path: str) -> str:
        resolved = posixpath.normpath(posixpath.join(ROOT, path))
        if not resolved.startswith(f"{ROOT}/"):
            raise OutsideStorageError(f"Not a path in the storage: {path}")
        return resolved

    def _content(self, path: str) -> bytes:
        resolved = self._resolve(path)
        if resolved not in self.files:
            raise FileNotFoundError(
                errno.ENOENT, "File is missing from storage", resolved
            )
        return self.files[resolved]
