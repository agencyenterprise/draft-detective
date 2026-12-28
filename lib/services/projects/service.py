import logging
import uuid
from collections import defaultdict
from collections.abc import Sequence
from datetime import date

from fastapi.exceptions import HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import Select, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import col

from lib.config.database import get_async_db_session
from lib.models.chat_thread import ChatThread, ChatThreadKind
from lib.models.file import UPLOADED_ROLES, File
from lib.models.project import AccessLevel, FeedbackVisibility, Project, ProjectKind
from lib.models.user import User, UserRole
from lib.models.workflow_run import (
    ACTIVE_WORKFLOW_RUN_STATUSES,
    WorkflowRun,
)
from lib.services import conversations
from lib.services.chat.thread_state import delete_thread_state
from lib.services.file_artifacts_service.file_artifacts_service import (
    FileArtifactsService,
)
from lib.services.files.service import (
    delete_project_files,
    find_main_file,
)
from lib.services.projects.share_links import get_resource_by_token
from lib.services.references.service import (
    remove_fetch_result_for_file,
    remove_file_from_references,
)
from lib.services.workflow_runs.service import (
    WorkflowRunDetail,
    cancel_workflow_run,
)
from lib.workflows.document_processing.state import DocumentProcessingState
from lib.workflows.models import WorkflowRunType
from lib.workflows.registry import available_workflow_type_values, get_all_manifests

logger = logging.getLogger(__name__)

MAX_PROJECT_PAGE_SIZE = 200


class ProjectListItem(BaseModel):
    project: Project = Field(description="The project")
    workflow_runs: list[WorkflowRun] = Field(
        default_factory=list,
        description="The workflow runs for the project",
    )


class ProjectListPage(BaseModel):
    items: list[ProjectListItem] = Field(description="The projects on this page")
    total: int = Field(description="Number of projects matching the query overall")
    limit: int = Field(description="Page size that was applied")
    offset: int = Field(description="Number of projects skipped before this page")


class ProjectCreated(BaseModel):
    """A project just created, with the creator's access to it."""

    project: Project
    access_level: AccessLevel = Field(
        description="The access level of the current user for this project",
    )


class UpdateProjectRequest(BaseModel):
    title: str | None = None
    publication_date: date | None = None
    feedback_visibility: FeedbackVisibility | None = None
    group_by_severity: bool | None = None


async def _last_group_by_severity(session: AsyncSession, user: User) -> bool:
    """The setting on the user's most recent own project, so a new one carries it on.

    Projects shared with the user don't count, nor live reports' projects. With no
    project yet, grouping is on.
    """
    stmt = (
        select(col(Project.group_by_severity))
        .where(
            col(Project.user_id) == user.id,
            # A live report's project takes the default and is never shown grouped.
            col(Project.kind) == ProjectKind.REVIEW,
        )
        .order_by(col(Project.created_at).desc())
        .limit(1)
    )
    last = (await session.execute(stmt)).scalars().first()
    return True if last is None else last


async def create_project(
    title: str,
    user: User,
    publication_date: date | None = None,
    group_by_severity: bool | None = None,
    kind: ProjectKind = ProjectKind.REVIEW,
) -> Project:
    async with get_async_db_session() as session:
        if group_by_severity is None:
            group_by_severity = await _last_group_by_severity(session, user)
        project = Project(
            title=title,
            user_id=user.id,
            publication_date=publication_date,
            group_by_severity=group_by_severity,
            kind=kind,
        )
        session.add(project)
        await session.commit()
        await session.refresh(project)
        return project


def _user_projects_query(user: User, search: str | None) -> Select[tuple[Project]]:
    """Projects owned by ``user``, narrowed by every whitespace-separated search term.

    Live reports' projects are left out: the /live-reports page lists those.
    """
    stmt = select(Project).where(
        col(Project.user_id) == user.id, col(Project.kind) == ProjectKind.REVIEW
    )
    for term in (search or "").split():
        stmt = stmt.where(col(Project.title).ilike(f"%{term}%"))
    return stmt


async def _count_user_projects(
    session: AsyncSession, user: User, search: str | None
) -> int:
    count_stmt = select(func.count()).select_from(
        _user_projects_query(user, search).subquery()
    )
    return (await session.execute(count_stmt)).scalar_one()


async def _live_runs_by_project(
    session: AsyncSession, project_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, list[WorkflowRun]]:
    """Current-revision runs of live workflow types, grouped by project."""
    runs_by_project: dict[uuid.UUID, list[WorkflowRun]] = defaultdict(list)
    if not project_ids:
        return runs_by_project
    stmt = (
        select(WorkflowRun)
        .join(Project, col(Project.id) == col(WorkflowRun.project_id))
        .where(col(WorkflowRun.project_id).in_(project_ids))
        .where(col(WorkflowRun.revision) == col(Project.current_revision))
        # Retired types have no manifest to render under, so they are hidden.
        .where(col(WorkflowRun.type).in_(available_workflow_type_values()))
        # Map versions have their own history and status in the admin tab.
        .where(col(WorkflowRun.type) != WorkflowRunType.REASONING_MAP)
        .order_by(col(WorkflowRun.created_at).asc())
    )
    for run in (await session.execute(stmt)).scalars().all():
        if run.project_id is not None:
            runs_by_project[run.project_id].append(run)
    return runs_by_project


async def get_user_projects(
    user: User,
    search: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> ProjectListPage:
    """One page of a user's projects, newest activity first, with their live runs.

    Projects are paged on their own before runs are attached, so a project with
    many runs never eats into the page size and the total counts projects.
    ``limit`` is clamped to [1, MAX_PROJECT_PAGE_SIZE] and ``offset`` to >= 0 so
    no caller can produce an unbounded or invalid query; the applied values are
    echoed back in the page.
    """
    limit = min(max(limit, 1), MAX_PROJECT_PAGE_SIZE)
    offset = max(offset, 0)

    async with get_async_db_session() as session:
        total = await _count_user_projects(session, user, search)
        page_stmt = (
            _user_projects_query(user, search)
            .order_by(col(Project.last_updated_at).desc(), col(Project.id).desc())
            .limit(limit)
            .offset(offset)
        )
        projects = list((await session.execute(page_stmt)).scalars().all())
        runs_by_project = await _live_runs_by_project(
            session, [project.id for project in projects]
        )
        return ProjectListPage(
            items=[
                ProjectListItem(
                    project=project, workflow_runs=runs_by_project[project.id]
                )
                for project in projects
            ],
            total=total,
            limit=limit,
            offset=offset,
        )


async def get_project_by_id(project_id: str) -> Project | None:
    try:
        project_uuid = uuid.UUID(project_id)
    except ValueError:
        return None

    async with get_async_db_session() as session:
        stmt = select(Project).where(col(Project.id) == project_uuid)
        result = await session.execute(stmt)
        return result.scalar_one_or_none()


def strip_converted_markdown(workflow_runs: Sequence[WorkflowRunDetail]) -> None:
    """Blank the converted markdown in document-processing state, in place.

    Each converted document can be as long as the main one, and the MCP
    get_workflow_run tool hands the state to an agent's context, which has no
    use for it. TODO: we should have a better way to do this. `markdown` is
    declared `str` but we blank it here to shrink the serialized payload.
    """
    for run in workflow_runs:
        if isinstance(run.state, DocumentProcessingState) and run.state.file:
            run.state.file.markdown = None  # type: ignore[assignment]
            for converted_file in run.state.supporting_files or []:
                converted_file.markdown = None  # type: ignore[assignment]


async def get_main_document_markdown(project_id: str, revision: int) -> str | None:
    """Load the full markdown of the main document for a revision, or None if
    it isn't available yet (e.g. before document processing completes)."""
    main_file = await find_main_file(project_id, revision)
    if main_file is None:
        return None
    artifacts = FileArtifactsService(project_id, revision=revision)
    try:
        file_document = await artifacts.get_file_document(str(main_file.id))
    except ValueError:
        return None
    return file_document.markdown


async def get_project_access(
    project_id: str,
    user: User | None = None,
    share_token: str | None = None,
    required_level: AccessLevel = AccessLevel.READ,
) -> tuple[Project, AccessLevel]:
    """
    Central permission gate for project access.

    Access is resolved in priority order:
    1. Project owner → WRITE
    2. Admin + feedback_visibility=full_project → READ
    3. Valid share token → READ

    Args:
        project_id: The ID of the project
        user: The authenticated user, if any
        share_token: A share token, if provided (only grants READ; always evaluated but will never satisfy required_level=WRITE)
        required_level: Minimum access level required; raises 403 if resolved level is insufficient

    Returns:
        A tuple of (project, access_level)

    Raises:
        HTTPException: 404 if project not found, 403 if access is denied or insufficient
    """
    project = await get_project_by_id(project_id)

    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")

    access_level: AccessLevel | None = None

    if user is not None and project.user_id == user.id:
        access_level = AccessLevel.WRITE
    elif (
        user is not None
        and user.role == UserRole.ADMIN
        and project.feedback_visibility == FeedbackVisibility.FULL_PROJECT
    ):
        access_level = AccessLevel.READ
    elif share_token is not None:
        share_link = await get_resource_by_token(share_token)
        if share_link is not None and str(share_link.project_id) == project_id:
            access_level = AccessLevel.READ

    if access_level is None:
        raise HTTPException(status_code=403, detail="Access denied")

    if required_level == AccessLevel.WRITE and access_level != AccessLevel.WRITE:
        raise HTTPException(status_code=403, detail="Write access required")

    return project, access_level


async def get_project_files(project_id: str) -> list[File]:
    """Get a project's uploaded documents — not transient supporting
    candidates or derived artifacts like extracted images. Raises
    HTTPException if project not found."""

    async with get_async_db_session() as session:
        project_stmt = select(Project).where(col(Project.id) == project_id)
        project = (await session.execute(project_stmt)).scalar_one_or_none()

        if project is None:
            raise HTTPException(status_code=404, detail="Project not found")

        files_stmt = (
            select(File)
            .where(
                col(File.project_id) == project.id,
                col(File.role).in_(UPLOADED_ROLES),
            )
            .order_by(col(File.created_at).asc())
        )
        files_result = await session.execute(files_stmt)
        return list(files_result.scalars().all())


async def delete_project_file_with_cleanup(
    project_id: str, file_id: str, revision: int
) -> tuple[int, list[str]]:
    """
    Delete a file from a project and clean up all references to it.

    Performs three steps:
    1. Delete the file record and its disk content (unless shared with another project)
    2. Unlink the file from any ReferenceFileMatching matches
    3. Clear any ReferenceDownloader fetch result that pointed at this file

    Returns:
        (deleted_count, removed_reference_ids): number of files actually deleted and the
        list of reference IDs that were unlinked from the file.
    """
    deleted_count = await delete_project_files(project_id, target_file_ids=[file_id])
    if deleted_count == 0:
        return 0, []

    removed_reference_ids = await remove_file_from_references(
        project_id, file_id, revision=revision
    )
    await remove_fetch_result_for_file(project_id, file_id, revision=revision)

    return deleted_count, removed_reference_ids


async def update_user_project(
    project_id: str, request: UpdateProjectRequest, user: User
) -> Project:
    await get_project_access(project_id, user=user, required_level=AccessLevel.WRITE)

    async with get_async_db_session() as session:
        stmt = select(Project).where(col(Project.id) == project_id)
        result = await session.execute(stmt)
        project = result.scalar_one()

        if request.title is not None:
            project.title = request.title

        # Sent as null, the date is cleared; left out, it is kept.
        if "publication_date" in request.model_fields_set:
            project.publication_date = request.publication_date

        if request.feedback_visibility is not None:
            project.feedback_visibility = request.feedback_visibility

        if request.group_by_severity is not None:
            project.group_by_severity = request.group_by_severity

        await session.commit()
        await session.refresh(project)
        return project


async def update_project_title(project_id: str, title: str) -> None:
    async with get_async_db_session() as session:
        await session.execute(
            update(Project).where(col(Project.id) == project_id).values(title=title)
        )
        await session.commit()


async def create_new_revision(
    project_id: str, user: User
) -> tuple[int, list[WorkflowRunType]]:
    """
    Create a new revision for a project.

    Cancels running workflows of the current revision, increments the revision
    counter, and returns the new revision number along with the previously run
    workflow types that opt into re-running on a new revision.
    """
    project, _ = await get_project_access(
        project_id, user=user, required_level=AccessLevel.WRITE
    )

    old_revision = project.current_revision
    new_revision = old_revision + 1

    async with get_async_db_session() as session:
        # Cancel the old revision's active workflows, except those whose runs
        # do not depend on the revision (see `independent_runs`)
        active_runs_stmt = select(WorkflowRun).where(
            col(WorkflowRun.project_id) == project_id,
            col(WorkflowRun.revision) == old_revision,
            col(WorkflowRun.status).in_(ACTIVE_WORKFLOW_RUN_STATUSES),
        )
        active_runs = (await session.execute(active_runs_stmt)).scalars().all()

    manifests = get_all_manifests()
    for run in active_runs:
        manifest = manifests.get(run.type)
        if manifest is not None and manifest.independent_runs:
            continue
        await cancel_workflow_run(str(run.id), project_id)

    async with get_async_db_session() as session:
        # Collect previous workflow types
        types_stmt = (
            select(col(WorkflowRun.type))
            .where(
                col(WorkflowRun.project_id) == project_id,
                col(WorkflowRun.revision) == old_revision,
            )
            .distinct()
        )
        result = await session.execute(types_stmt)
        ran_before: list[WorkflowRunType] = []
        for row in result.all():
            if not isinstance(row[0], str):
                ran_before.append(row[0])
                continue
            try:
                ran_before.append(WorkflowRunType(row[0]))
            except ValueError:
                # Retired/unknown type still present in old rows — there is no
                # workflow left to re-run, so drop it instead of failing the
                # whole revision.
                logger.warning(
                    f"Skipping unknown workflow type {row[0]!r} from revision "
                    f"{old_revision} of project {project_id}"
                )
        # Workflows can opt out of being re-run automatically. The Review
        # Assistant does: a request reads the documents it was given, not the
        # current draft, so firing it again the moment a revision is created
        # would repeat an expensive run on the same inputs.
        #
        # An enum value whose manifest has been retired has nothing left to run,
        # so it is dropped here too — the enum member outlives the workflow so
        # old rows keep deserializing.
        previous_workflow_types = [
            workflow_type
            for workflow_type in ran_before
            if workflow_type in manifests
            and manifests[workflow_type].auto_rerun_on_new_revision
        ]

        # Increment project revision
        await session.execute(
            update(Project)
            .where(col(Project.id) == project_id)
            .values(current_revision=new_revision)
        )
        if project.kind == ProjectKind.LIVE_REPORT:
            # The first turn attaches the source. A new revision needs its own
            # conversation and intake. Keep previous turns and files intact.
            await session.execute(
                update(ChatThread)
                .where(col(ChatThread.project_id) == project.id)
                .where(col(ChatThread.kind) == ChatThreadKind.LIVE_REPORT)
                .where(col(ChatThread.is_archived).is_(False))
                .values(is_archived=True)
            )

        await session.commit()

    logger.info(
        f"Created revision {new_revision} for project {project_id} "
        f"(previous types: {[t.value for t in previous_workflow_types]})"
    )

    return new_revision, previous_workflow_types


async def delete_project(project_id: str, user: User) -> None:
    """Delete a project, its files and the conversations in it."""

    await get_project_access(project_id, user=user, required_level=AccessLevel.WRITE)

    async with get_async_db_session() as session:
        project_stmt = select(Project).where(col(Project.id) == project_id)
        project = (await session.execute(project_stmt)).scalar_one()
        # A conversation in the project can't outlive it (RESTRICT): its conversation
        # row, and the thread with it, go first, in the same transaction.
        conversations_in = (
            (
                await session.execute(
                    select(col(ChatThread.id)).where(
                        col(ChatThread.project_id) == project.id
                    )
                )
            )
            .scalars()
            .all()
        )
        for thread_id in conversations_in:
            await conversations.remove(session, thread_id)

        await delete_project_files(project_id)

        await session.delete(project)
        await session.commit()
    # What the conversations said lives in the checkpointer, outside the transaction.
    for thread_id in conversations_in:
        await delete_thread_state(str(thread_id))
