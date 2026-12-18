"""A live report's project: the document a live report works on.

The page uploads the report into a project of kind ``live_report`` and processes it
like any project's document, so the original is kept and its images are extracted.
The live report's thread then points at the project (``chat_threads.project_id``),
as every live report's does: its first turn reads the document from there, and its
agents may view the project's images. A project can hold several conversations.
The project list leaves these projects out. Deleting the project deletes its
conversations (``projects.service.delete_project``); deleting its last live report
deletes the project (``release_project``).
"""

import uuid
from typing import Literal

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlmodel import col

from lib.config.database import get_async_db_session
from lib.models.chat_thread import ChatThread
from lib.models.project import AccessLevel, Project, ProjectKind
from lib.models.user import User
from lib.models.workflow_run import ACTIVE_WORKFLOW_RUN_STATUSES, WorkflowRunStatus
from lib.services.chat.history import ChatAttachment
from lib.services.files.service import find_main_file
from lib.services.projects.service import (
    delete_project,
    get_main_document_markdown,
    get_project_access,
    get_project_by_id,
)
from lib.services.workflow_runs.service import get_project_workflow_run_by_type
from lib.workflows.models import WorkflowRunType

# Where a live report's document stands: never fully uploaded, being read, couldn't
# be read (or its reading never started), or read and ready for the first turn.
ReadState = Literal["missing", "reading", "failed", "ready"]


class DocumentNotReady(Exception):
    """The project's main document isn't ready for the first turn."""

    def __init__(self, state: ReadState) -> None:
        super().__init__(state)
        self.state = state


async def read_state(project_id: uuid.UUID) -> ReadState:
    """Where the project's main document stands, from its file and the run that
    reads it."""

    project = await get_project_by_id(str(project_id))
    if project is None:
        return "missing"
    revision = project.current_revision
    if await find_main_file(project_id, revision) is None:
        return "missing"
    run = await get_project_workflow_run_by_type(
        str(project_id), WorkflowRunType.DOCUMENT_PROCESSING, revision
    )
    if run is None:
        return "failed"
    if run.status in ACTIVE_WORKFLOW_RUN_STATUSES:
        return "reading"
    return "ready" if run.status == WorkflowRunStatus.COMPLETED else "failed"


async def live_report_project(project_id: uuid.UUID, user: User) -> Project:
    """The project a new live report may keep its document in: one the user can
    write to, made for a live report. 404 or 403 otherwise, as for any project."""

    project, _ = await get_project_access(
        str(project_id), user=user, required_level=AccessLevel.WRITE
    )
    if project.kind != ProjectKind.LIVE_REPORT:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="A live report keeps its document in a live report's project.",
        )
    return project


async def release_project(project_id: uuid.UUID, user: User) -> None:
    """After a live report is deleted: delete its project too, when it was made for a
    live report and no conversation uses it any more, so no hidden project is left
    behind. A project made on the projects page, or one another conversation still
    uses, stays."""

    project = await get_project_by_id(str(project_id))
    if project is None or project.kind != ProjectKind.LIVE_REPORT:
        return
    async with get_async_db_session() as session:
        used = await session.execute(
            select(col(ChatThread.id)).where(col(ChatThread.project_id) == project_id)
        )
        if used.first() is not None:
            return
    await delete_project(str(project_id), user)


async def project_document(project_id: uuid.UUID) -> ChatAttachment:
    """The project's main document, as the first turn attaches it: the uploaded
    file's name and its markdown, images as ``draftdetective://`` references."""

    state = await read_state(project_id)
    if state != "ready":
        raise DocumentNotReady(state)
    project = await get_project_by_id(str(project_id))
    revision = project.current_revision if project else 1
    main = await find_main_file(project_id, revision)
    markdown = await get_main_document_markdown(str(project_id), revision)
    if main is None or not markdown or not markdown.strip():
        raise DocumentNotReady("failed")
    return ChatAttachment(name=main.file_name, text=markdown)
