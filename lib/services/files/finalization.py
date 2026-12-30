"""
Shared file finalization logic for uploads.

Handles MIME detection, storing the file and database record creation.
Used by TUS resumable uploads and by the MCP tools, which pass content inline.
"""

import asyncio
import logging
import os
import uuid
from pathlib import Path

import magic

from lib.models.file import File, FileRole
from lib.services.files.service import create_file_record
from lib.services.storage.current import get_storage

logger = logging.getLogger(__name__)


def validate_filename(filename: str) -> None:
    """Validate filename has no path separators."""
    if not filename or not filename.strip():
        raise ValueError("Uploaded file has no filename")
    if os.sep in filename or (os.altsep and os.altsep in filename):
        raise ValueError("Filename cannot contain path separators")


async def finalize_file(
    source: bytes | Path,
    filename: str,
    project_id: uuid.UUID,
    user_id: uuid.UUID,
    role: FileRole,
    revision: int | None = None,
) -> File:
    """Store an uploaded file and create its record.

    ``source`` is the file's content, or its path on this machine's disk (a finished
    TUS upload). A file at a path is moved: it is gone once stored.
    """
    validate_filename(filename)
    extension = os.path.splitext(filename)[1]
    storage = get_storage()

    if isinstance(source, bytes):
        file_type = magic.from_buffer(source, mime=True)
        stored = await storage.save(source, extension)
    else:
        file_type = await asyncio.to_thread(_mime_type, source)
        stored = await storage.save_file(str(source), extension)

    if stored.size == 0:
        logger.warning("Uploaded file %s is empty", filename)

    return await create_file_record(
        project_id=project_id,
        file_name=filename,
        file_path=stored.path,
        file_type=file_type,
        file_size=stored.size,
        content_hash=stored.content_hash,
        role=role,
        uploaded_by=user_id,
        revision=revision,
    )


def _mime_type(path: Path) -> str:
    # libmagic names an empty file differently when it opens it: "inode/x-empty".
    if path.stat().st_size == 0:
        return magic.from_buffer(b"", mime=True)
    return magic.from_file(str(path), mime=True)
