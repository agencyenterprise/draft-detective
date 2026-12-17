"""A live report's project: the document a live report works on.

The page uploads the report into a project of kind ``live_report`` and processes it
like any project's document, so the original is kept and its images are extracted.
The live report's thread then points at the project (``chat_threads.project_id``),
as every live report's does: its first turn reads the document from there, and its
agents may view the project's images. The project list leaves these projects out;
deleting the project deletes the live report (``projects.service.delete_project``).
"""

import uuid

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlmodel import col

from lib.config.database import get_async_db_session
from lib.models.chat_thread import ChatThread
from lib.models.project import AccessLevel, Project, ProjectKind
from lib.models.user import User
from lib.services.chat.history import ChatAttachment
from lib.services.files.service import find_main_file
from lib.services.projects.service import (
    get_main_document_markdown,
    get_project_access,
    get_project_by_id,
)


class DocumentNotReady(Exception):
    """The project's main document hasn't been read into markdown yet."""


async def live_report_project(project_id: uuid.UUID, user: User) -> Project:
    """The project a new live report may keep its document in: one the user can
    write to, made for a live report, holding none yet. 404 or 403 otherwise, as for
    any project; 409 when it holds a live report already."""

    project, _ = await get_project_access(
        str(project_id), user=user, required_level=AccessLevel.WRITE
    )
    if project.kind != ProjectKind.LIVE_REPORT:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="A live report keeps its document in a live report's project.",
        )
    if await _has_live_report(project_id):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This project already holds a live report.",
        )
    return project


async def _has_live_report(project_id: uuid.UUID) -> bool:
    async with get_async_db_session() as session:
        found = await session.execute(
            select(col(ChatThread.id)).where(col(ChatThread.project_id) == project_id)
        )
        return found.first() is not None


async def project_document(project_id: uuid.UUID) -> ChatAttachment:
    """The project's main document, as the first turn attaches it: the uploaded
    file's name and its markdown, images as ``draftdetective://`` references."""

    project = await get_project_by_id(str(project_id))
    if project is None:
        raise DocumentNotReady
    revision = project.current_revision
    main = await find_main_file(project_id, revision)
    markdown = await get_main_document_markdown(str(project_id), revision)
    if main is None or not markdown or not markdown.strip():
        raise DocumentNotReady
    return ChatAttachment(name=main.file_name, text=markdown)
