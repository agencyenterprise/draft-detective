"""Queries behind the dashboard's failed runs.

Same rules as the main aggregates (see `queries`): runs are placed in the
window by `created_at`, so these failures are the ones the per-workflow
"Failed" column counts, and the ignore list removes the runs on an ignored
user's projects.

Reading is split by cost. Grouping needs only each run's reason and message
(`get_failure_rows`); the document a run reviewed is joined only for the few
runs a table lists (`get_failed_run_details`), so a long document's text is
never read for runs nobody sees.
"""

import uuid
from collections.abc import Collection, Sequence
from datetime import datetime

from sqlalchemy import Row, and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement
from sqlmodel import col

from lib.models.file import File, FileRole
from lib.models.project import Project
from lib.models.user import User
from lib.models.workflow_run import WorkflowRun, WorkflowRunStatus
from lib.services.admin_dashboard.failure_grouping import (
    FailureRow,
    cause_key,
    estimate_pages,
    failure_signature,
)
from lib.services.admin_dashboard.failure_models import DashboardFailedRun
from lib.services.admin_dashboard.queries import (
    _in_current,
    _run_owner_not_ignored,
)
from lib.services.admin_dashboard.window import DashboardWindow
from lib.workflows.registry import get_all_manifests

# Grouping reads the failed runs in the window, newest first. A failure storm
# (a gateway outage failing every run for a day) must not turn the page into a
# bulk export: past this many, the causes describe the most recent ones and the
# response says how many they cover.
MAX_FAILED_RUNS_READ = 10_000


def _failed_at() -> ColumnElement[datetime]:
    """When a run failed: the newest-first order. A run is in the window by its
    creation, but a long one created early can fail after a short one created
    later. Rows without an end time fall back to their creation."""
    return func.coalesce(col(WorkflowRun.completed_at), col(WorkflowRun.created_at))


def _failed_in_window(
    window: DashboardWindow,
    ignored_user_ids: Collection[uuid.UUID],
    workflow_type: str | None,
) -> list[ColumnElement[bool]]:
    conditions = [
        col(WorkflowRun.status) == WorkflowRunStatus.FAILED,
        _in_current(window, col(WorkflowRun.created_at)),
        _run_owner_not_ignored(ignored_user_ids),
    ]
    if workflow_type is not None:
        conditions.append(col(WorkflowRun.type) == workflow_type)
    return conditions


async def count_failed_runs(
    session: AsyncSession,
    window: DashboardWindow,
    ignored_user_ids: Collection[uuid.UUID] = (),
) -> int:
    """Every failed run in the window, uncapped."""
    stmt = select(func.count()).where(
        *_failed_in_window(window, ignored_user_ids, None)
    )
    return int((await session.execute(stmt)).scalar_one())


async def get_failure_rows(
    session: AsyncSession,
    window: DashboardWindow,
    ignored_user_ids: Collection[uuid.UUID] = (),
    workflow_type: str | None = None,
) -> list[FailureRow]:
    """The window's failed runs, the latest to fail first, up to `MAX_FAILED_RUNS_READ`."""
    stmt = (
        select(
            col(WorkflowRun.id),
            col(WorkflowRun.type),
            col(WorkflowRun.failure_reason),
            col(WorkflowRun.failure_message),
            col(WorkflowRun.created_at),
            col(WorkflowRun.completed_at),
        )
        .where(*_failed_in_window(window, ignored_user_ids, workflow_type))
        .order_by(_failed_at().desc())
        .limit(MAX_FAILED_RUNS_READ)
    )
    return [
        FailureRow(
            run_id=run_id,
            workflow_type=_slug(run_type),
            reason=reason,
            message=message,
            created_at=created_at,
            failed_at=failed_at,
        )
        for run_id, run_type, reason, message, created_at, failed_at in (
            await session.execute(stmt)
        ).all()
    ]


def _slug(workflow_type: object) -> str:
    """The persisted slug, whether the driver hands back the enum or the string."""
    return str(getattr(workflow_type, "value", workflow_type))


def _main_document_of_run() -> ColumnElement[bool]:
    return and_(
        col(File.project_id) == col(WorkflowRun.project_id),
        col(File.revision) == col(WorkflowRun.revision),
        col(File.role) == FileRole.MAIN,
    )


async def get_failed_run_details(
    session: AsyncSession, run_ids: Sequence[uuid.UUID]
) -> list[DashboardFailedRun]:
    """The listed runs with their owner and document, the latest to fail first.

    Callers pass a capped list of ids: each run's document text is measured.
    """
    if not run_ids:
        return []
    stmt = (
        select(
            col(WorkflowRun.id),
            col(WorkflowRun.type),
            col(WorkflowRun.created_at),
            col(WorkflowRun.started_at),
            col(WorkflowRun.completed_at),
            col(WorkflowRun.failure_reason),
            col(WorkflowRun.failure_message),
            col(WorkflowRun.model),
            col(User.name),
            col(User.email),
            col(File.file_type),
            col(File.file_size),
            func.length(col(File.markdown)),
        )
        .outerjoin(Project, col(Project.id) == col(WorkflowRun.project_id))
        .outerjoin(User, col(User.id) == col(Project.user_id))
        .outerjoin(File, _main_document_of_run())
        .where(col(WorkflowRun.id).in_(list(run_ids)))
        .order_by(_failed_at().desc())
    )
    names = {
        workflow_type.value: manifest.name
        for workflow_type, manifest in get_all_manifests().items()
    }
    return [_failed_run(row, names) for row in (await session.execute(stmt)).all()]


def _failed_run(row: Row, names: dict[str, str]) -> DashboardFailedRun:
    """One row of `get_failed_run_details`, in its column order."""
    (
        run_id,
        workflow_type,
        created_at,
        started_at,
        failed_at,
        reason,
        message,
        model,
        user_name,
        user_email,
        document_type,
        document_bytes,
        document_characters,
    ) = row
    slug = _slug(workflow_type)
    signature = failure_signature(message)
    return DashboardFailedRun(
        run_id=run_id,
        workflow_type=slug,
        workflow_name=names.get(slug, slug.replace("_", " ").title()),
        created_at=created_at,
        started_at=started_at,
        failed_at=failed_at,
        reason=reason,
        message=message,
        signature=signature,
        cause_key=cause_key(reason, signature),
        model=model,
        user_name=user_name,
        user_email=user_email,
        document_type=document_type,
        document_bytes=document_bytes,
        document_characters=document_characters,
        estimated_pages=estimate_pages(document_characters),
    )
