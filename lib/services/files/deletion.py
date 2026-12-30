"""Delete stored files that no row needs any more."""

import logging
import uuid
from collections.abc import Iterable

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import col

from lib.models.file import File
from lib.services.storage.current import get_storage

logger = logging.getLogger(__name__)


async def is_path_shared(session: AsyncSession, path: str, file_id: uuid.UUID) -> bool:
    """
    Check whether any other file row references the same stored file.

    Stored files are content-addressed and deduplicated, so the same path can be
    shared across projects and also within one (e.g. the same figure extracted
    from two revisions of a document). Excluding by file id — with rows already
    deleted this transaction flushed out of the count — means the stored file
    goes only when its last referencing row does.
    """
    stmt = (
        select(func.count())
        .select_from(File)
        .where(
            col(File.id) != file_id,
            or_(col(File.file_path) == path, col(File.original_file_path) == path),
        )
    )
    result = await session.execute(stmt)
    count = result.scalar_one()
    return count > 0


async def delete_stored_files(paths: Iterable[str]) -> None:
    """Delete files whose last row is gone.

    Call it only after the commit that removed the rows: a failed transaction
    restores them, and restored rows must never point at deleted files. Best effort,
    since by then there is nothing to undo.
    """
    for path in paths:
        try:
            await get_storage().delete(path)
            logger.info("Deleted stored file %s", path)
        except Exception as e:
            logger.error("Error deleting stored file %s: %s", path, e)
