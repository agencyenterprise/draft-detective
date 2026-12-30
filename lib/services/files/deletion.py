"""Delete stored files that no row needs any more."""

import logging
from collections.abc import Iterable

from sqlalchemy import exists, or_, select
from sqlmodel import col

from lib.config.database import get_async_db_session
from lib.models.file import File
from lib.services.storage.current import get_storage

logger = logging.getLogger(__name__)


async def delete_unreferenced_files(paths: Iterable[str]) -> None:
    """Delete each stored file, unless a row still points at it.

    Call it once the rows that named them are gone and committed: a failed
    transaction restores its rows, and those must never point at deleted files. Rows
    are looked up just before each delete, so one another request added meanwhile
    keeps its file. Best effort, since by then there is nothing to undo.
    """
    for path in set(paths):
        try:
            if await _is_referenced(path):
                continue
            await get_storage().delete(path)
            logger.info("Deleted stored file %s", path)
        except Exception as e:
            logger.error("Error deleting stored file %s: %s", path, e)


async def _is_referenced(path: str) -> bool:
    """Whether any file row names this stored file.

    Stored files are content-addressed and deduplicated, so the same path can be
    shared across projects and also within one (e.g. the same figure extracted
    from two revisions of a document).
    """
    named = or_(col(File.file_path) == path, col(File.original_file_path) == path)
    async with get_async_db_session() as session:
        return bool((await session.execute(select(exists().where(named)))).scalar())
