"""Live reports: a live report is a project of kind ``live_report``.

The project holds the published report the live report brings up to date, read like
any project's document: the original is kept and its images are extracted. Every
check starts from the project: whether the live report exists, who may open it, and
where its report stands. The project list leaves these projects out; the
/live-reports page lists them.

The live report's agent talks in a conversation of the project
(``chat_threads.project_id``). A project can hold several conversations; for now a
live report uses one, its latest, created the first time it's opened. Its first turn
reads the report from the project, and its agents may view the project's images.
Deleting the project deletes its conversations (``projects.service.delete_project``).
"""

import uuid
from datetime import UTC, datetime
from typing import Literal

from fastapi import HTTPException, status
from pydantic import BaseModel
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import col

from lib.config.database import get_async_db_session
from lib.models.chat_thread import STALE_TURN, ChatThread, ChatThreadKind
from lib.models.project import AccessLevel, Project, ProjectKind
from lib.models.user import User
from lib.models.workflow_run import (
    ACTIVE_WORKFLOW_RUN_STATUSES,
    WorkflowRun,
    WorkflowRunStatus,
)
from lib.services import chat_thread_service
from lib.services.chat.history import ChatAttachment
from lib.services.chat_thread_service import ThreadCursor, escape_like
from lib.services.files.service import find_main_file
from lib.services.projects.service import (
    get_main_document_markdown,
    get_project_access,
    get_project_by_id,
)
from lib.services.workflow_runs.service import get_project_workflow_run_by_type
from lib.workflows.models import WorkflowRunType

# Where a live report's report stands: never fully uploaded, being read, couldn't be
# read (or its reading never started), or read and ready for the first turn.
ReadState = Literal["missing", "reading", "failed", "ready"]


class LiveReportSummary(BaseModel):
    """A live report as the list shows it: its project, and its latest activity."""

    id: uuid.UUID
    title: str
    last_updated_at: datetime
    is_running: bool


class DocumentNotReady(Exception):
    """The project's report isn't ready for the first turn."""

    def __init__(self, state: ReadState) -> None:
        super().__init__(state)
        self.state = state


async def live_report(
    project_id: uuid.UUID, user: User, level: AccessLevel = AccessLevel.READ
) -> Project:
    """The live report, checked as its project: 404 unless the project is one the
    user may reach at ``level`` and a live report."""

    project, _ = await get_project_access(
        str(project_id), user=user, required_level=level
    )
    if project.kind != ProjectKind.LIVE_REPORT:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Live report not found"
        )
    return project


async def _latest(session: AsyncSession, project_id: uuid.UUID) -> ChatThread | None:
    found = await session.execute(
        select(ChatThread)
        .where(
            col(ChatThread.project_id) == project_id,
            col(ChatThread.kind) == ChatThreadKind.LIVE_REPORT,
        )
        .where(col(ChatThread.is_archived).is_(False))
        .order_by(col(ChatThread.last_updated_at).desc(), col(ChatThread.id))
        .limit(1)
    )
    return found.scalar_one_or_none()


async def latest_conversation(project_id: uuid.UUID) -> ChatThread | None:
    """The live report's conversation: the latest of its project's."""

    async with get_async_db_session() as session:
        return await _latest(session, project_id)


async def open_conversation(project: Project, user: User) -> ChatThread:
    """The live report's conversation, created the first time it's opened. The
    project's row stays locked between the check and the insert, so two first opens
    at once get the same conversation."""

    async with get_async_db_session() as session:
        await session.execute(
            select(col(Project.id))
            .where(col(Project.id) == project.id)
            .with_for_update()
        )
        thread = await _latest(session, project.id)
        if thread is None:
            thread = await chat_thread_service.add_thread(
                session, user, project.title, ChatThreadKind.LIVE_REPORT, project.id
            )
            await session.commit()
            await session.refresh(thread)
        return thread


async def list_live_reports(
    user: User,
    *,
    search: str | None = None,
    limit: int | None = None,
    after: ThreadCursor | None = None,
) -> list[LiveReportSummary]:
    """The user's live reports, most recent activity first: a report's is its latest
    conversation's, or its project's before it has one. ``search`` keeps the titles
    that contain every word; ``after`` starts the page after a report already listed."""

    stale = datetime.now(UTC) - STALE_TURN
    talks = (
        select(
            col(ChatThread.project_id).label("project_id"),
            func.max(col(ChatThread.last_updated_at)).label("updated"),
            func.bool_or(
                and_(
                    col(ChatThread.turn_started_at).is_not(None),
                    col(ChatThread.turn_seen_at) > stale,
                )
            ).label("running"),
        )
        .where(col(ChatThread.project_id).is_not(None))
        .where(col(ChatThread.is_archived).is_(False))
        .group_by(col(ChatThread.project_id))
        .subquery()
    )
    maps = (
        select(
            col(WorkflowRun.project_id).label("project_id"),
            func.max(col(WorkflowRun.last_updated_at)).label("updated"),
            func.bool_or(
                col(WorkflowRun.status).in_(ACTIVE_WORKFLOW_RUN_STATUSES)
            ).label("running"),
        )
        .where(col(WorkflowRun.type) == WorkflowRunType.REASONING_MAP)
        .group_by(col(WorkflowRun.project_id))
        .subquery()
    )
    updated = func.greatest(
        maps.c.updated, func.coalesce(talks.c.updated, col(Project.last_updated_at))
    )
    stmt = (
        select(
            col(Project.id),
            col(Project.title),
            updated.label("updated"),
            or_(
                func.coalesce(maps.c.running, False),
                func.coalesce(talks.c.running, False),
            ),
        )
        .outerjoin(maps, maps.c.project_id == col(Project.id))
        .outerjoin(talks, talks.c.project_id == col(Project.id))
        .where(
            col(Project.user_id) == user.id,
            col(Project.kind) == ProjectKind.LIVE_REPORT,
        )
        # The id breaks ties, so the order is total and a cursor is exact.
        .order_by(updated.desc(), col(Project.id))
    )
    if after is not None:
        stmt = stmt.where(
            or_(
                updated < after.last_updated_at,
                and_(updated == after.last_updated_at, col(Project.id) > after.id),
            )
        )
    for word in (search or "").split():
        stmt = stmt.where(
            col(Project.title).ilike(f"%{escape_like(word)}%", escape="\\")
        )
    if limit is not None:
        stmt = stmt.limit(limit)
    async with get_async_db_session() as session:
        rows = (await session.execute(stmt)).all()
    return [
        LiveReportSummary(id=i, title=t, last_updated_at=u, is_running=bool(r))
        for i, t, u, r in rows
    ]


async def read_state(project_id: uuid.UUID) -> ReadState:
    """Where the project's report stands, from its file and the run that reads it."""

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


async def project_document(project_id: uuid.UUID) -> ChatAttachment:
    """The project's report, as the first turn attaches it: the uploaded file's name
    and its markdown, images as ``draftdetective://`` references."""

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
