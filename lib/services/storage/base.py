"""What the app asks of the place uploaded files are kept in.

Everything that saves, reads or deletes a stored file goes through ``Storage``
(``get_storage()`` in ``current.py``), so that where files live is one module's
business. Files are content-addressed: a file is stored once, under its hash and
extension, whoever uploads it.
"""

import os
from contextlib import AbstractAsyncContextManager
from typing import Protocol

from fastapi import Response
from pydantic import BaseModel, Field
from xxhash import xxh128

_CHUNK_SIZE = 1024 * 1024


class OutsideStorageError(ValueError):
    """A path that doesn't lead into the storage: never read, served or deleted."""


class StoredFile(BaseModel):
    """Where a saved file is, and what a ``files`` row records about it."""

    path: str = Field(description="What to keep in the row, and pass back to read it")
    content_hash: str
    size: int


class Storage(Protocol):
    """Stored files, named by the ``path`` that saving them returned.

    Each method also takes a key, the path inside the storage
    (``extracted_images/<hash>.png``). A path that leads out of the storage raises
    ``OutsideStorageError``, and one with no file raises ``FileNotFoundError``.
    """

    async def prepare(self) -> None:
        """Get ready to store files; called when the app starts."""

    def key(self, path: str) -> str:
        """The one key of the file ``path`` names, whether or not it exists.

        Rows spell a file's path in several ways (absolute, relative, its key), so
        compare keys to tell whether two of them name the same file.
        """

    async def save(
        self, content: bytes, extension: str, folder: str = ""
    ) -> StoredFile:
        """Store ``content``, or reuse the file that already holds it.

        ``extension`` keeps its dot and its case (``.pdf``), and may be empty. A file
        is stored whole or not at all.
        """

    async def save_file(
        self, source: str, extension: str, folder: str = ""
    ) -> StoredFile:
        """``save`` for a file on this machine's disk, which it takes: once stored,
        ``source`` is gone. When it fails, ``source`` is left in place."""

    async def read(self, path: str, limit: int | None = None) -> bytes:
        """The file's bytes, or its first ``limit``."""

    async def exists(self, path: str) -> bool: ...

    async def size(self, path: str) -> int: ...

    async def delete(self, path: str) -> None:
        """Delete the file. One that is already gone is no error."""

    async def download_response(
        self,
        path: str,
        *,
        media_type: str,
        filename: str,
        inline: bool = False,
        headers: dict[str, str] | None = None,
    ) -> Response:
        """The response that gives a client the file, named ``filename``."""

    def local_copy(self, path: str) -> AbstractAsyncContextManager[str]:
        """A path on this machine's disk holding the file, for as long as the block runs.

        For tools that need a real file. Its name is the stored one, extension
        included. It may be the stored file itself, so never write to it, or beside it.
        """


def content_key(content_hash: str, extension: str, folder: str = "") -> str:
    """The key a file is stored under."""
    return os.path.join(folder, content_hash + extension)


def hash_content(content: bytes) -> str:
    return xxh128(content).hexdigest()


def hash_file(path: str) -> str:
    """The file's hash, read a chunk at a time: an upload can be hundreds of MB."""
    digest = xxh128()
    with open(path, "rb") as file:
        while chunk := file.read(_CHUNK_SIZE):
            digest.update(chunk)
    return digest.hexdigest()
