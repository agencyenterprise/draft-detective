"""Service layer for workflow progress tracking."""

import logging
import uuid
from datetime import datetime

from sqlalchemy import or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import col

from lib.config.database import get_async_db_session
from lib.models.workflow_progress import ProgressLevel, WorkflowProgress
from lib.models.workflow_run import (
    ACTIVE_WORKFLOW_RUN_STATUSES,
    WorkflowRun,
    WorkflowRunType,
)

logger = logging.getLogger(__name__)


async def get_or_create_progress(
    workflow_run_id: uuid.UUID,
    name: str,
    level: ProgressLevel,
) -> uuid.UUID:
    """
    Get existing active progress entry by name, or create a new one.

    If an active (not completed) progress entry exists with the same
    (workflow_run_id, name), increment its total_steps and return its ID.
    Otherwise, create a new entry with total_steps=1.

    This enables automatic batching of parallel nodes with the same name.

    One INSERT ... ON CONFLICT DO UPDATE against the partial unique index on
    active (workflow_run_id, name) entries does it atomically, so parallel nodes
    never each create an entry, in any process. An entry that
    `increment_and_complete_if_done` completes first drops out of that index,
    and the node starts a new one instead of joining a finished batch.

    Args:
        workflow_run_id: ID of the workflow run
        name: Human-readable name
        level: Progress level (workflow, node, task)

    Returns:
        UUID of the progress entry (existing or newly created)
    """

    now = datetime.utcnow()
    stmt = (
        insert(WorkflowProgress)
        .values(
            id=uuid.uuid4(),
            workflow_run_id=workflow_run_id,
            name=name,
            level=level.value,
            current_step=0,
            total_steps=1,
            started_at=now,
            created_at=now,
            updated_at=now,
        )
        .on_conflict_do_update(
            index_elements=["workflow_run_id", "name"],
            index_where=col(WorkflowProgress.completed_at).is_(None),
            set_={
                "total_steps": col(WorkflowProgress.total_steps) + 1,
                "updated_at": now,
            },
        )
        .returning(col(WorkflowProgress.id))
    )
    async with get_async_db_session() as session:
        progress_id = (await session.execute(stmt)).scalar_one()
        await session.commit()
        return progress_id


async def _get_progress_by_id(
    session: AsyncSession, progress_id: uuid.UUID
) -> WorkflowProgress | None:
    """Get a progress entry by ID."""
    stmt = select(WorkflowProgress).where(col(WorkflowProgress.id) == progress_id)
    result = await session.execute(stmt)
    return result.scalar_one_or_none()


async def update_progress(
    progress_id: uuid.UUID,
    current_step: int | None = None,
    total_steps: int | None = None,
) -> None:
    """
    Update progress step counters.

    Args:
        progress_id: ID of the progress entry
        current_step: Update current step (optional)
        total_steps: Update total steps (optional)
    """
    async with get_async_db_session() as session:
        progress = await _get_progress_by_id(session, progress_id)

        if not progress:
            logger.warning(f"Progress entry {progress_id} not found")
            return

        if current_step is not None:
            progress.current_step = current_step
        if total_steps is not None:
            progress.total_steps = total_steps

        # Note: updated_at is handled by onupdate in the model
        await session.commit()


async def increment_and_complete_if_done(progress_id: uuid.UUID) -> bool:
    """
    Atomically increment current_step and mark complete if current >= total.

    This is used by the register_node decorator to track progress of parallel
    nodes. Each node calls this when it completes, and the progress is marked
    complete when all parallel nodes have finished.

    Args:
        progress_id: ID of the progress entry

    Returns:
        True if the progress was marked complete, False otherwise
    """
    async with get_async_db_session() as session:
        stmt = (
            select(WorkflowProgress)
            .where(col(WorkflowProgress.id) == progress_id)
            .with_for_update()  # Lock row to prevent race conditions
        )
        result = await session.execute(stmt)
        progress = result.scalar_one_or_none()

        if not progress:
            logger.warning(f"Progress entry {progress_id} not found")
            return False

        progress.current_step += 1

        if progress.current_step >= progress.total_steps:
            progress.completed_at = datetime.utcnow()
            await session.commit()
            return True

        await session.commit()
        return False


async def cancel_workflow_progress(
    project_id: uuid.UUID,
    workflow_type: WorkflowRunType,
    ending_run_id: uuid.UUID,
) -> None:
    """
    Mark the ending run's incomplete progress entries as completed, along with
    any left behind by earlier runs of the same project and workflow type.

    Called when a workflow run is cancelled or failed. Entries stuck from runs
    that have already ended are swept up too, but another run of the type that
    is still active (one running while this one waited in the queue behind it,
    or an independent run beside it) keeps its progress.

    Args:
        project_id: ID of the project whose workflow run is being ended
        workflow_type: Type of the workflow run being ended
        ending_run_id: ID of the workflow run being ended
    """
    async with get_async_db_session() as session:
        stmt = (
            select(WorkflowProgress)
            .join(
                WorkflowRun,
                col(WorkflowProgress.workflow_run_id) == col(WorkflowRun.id),
            )
            .where(
                col(WorkflowRun.project_id) == project_id,
                col(WorkflowRun.type) == workflow_type,
                col(WorkflowProgress.completed_at).is_(None),
                or_(
                    col(WorkflowProgress.workflow_run_id) == ending_run_id,
                    col(WorkflowRun.status).not_in(ACTIVE_WORKFLOW_RUN_STATUSES),
                ),
            )
        )
        result = await session.execute(stmt)
        incomplete = result.scalars().all()

        now = datetime.utcnow()
        for progress in incomplete:
            progress.completed_at = now

        if incomplete:
            await session.commit()


async def get_project_workflow_progress(
    project_id: uuid.UUID,
    revision: int,
) -> list[WorkflowProgress]:
    """
    Get all progress entries for workflow runs in a project revision.
    """
    async with get_async_db_session() as session:
        stmt = (
            select(WorkflowProgress)
            .join(
                WorkflowRun,
                col(WorkflowProgress.workflow_run_id) == col(WorkflowRun.id),
            )
            .where(
                col(WorkflowRun.project_id) == project_id,
                col(WorkflowRun.revision) == revision,
            )
        )
        stmt = stmt.order_by(col(WorkflowProgress.created_at))
        result = await session.execute(stmt)
        progress_list = result.scalars().all()
        return list(progress_list)
