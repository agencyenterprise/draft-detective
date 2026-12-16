"""The dashboard's failure rate by document size.

Same window and ignore rules as the main aggregates (see `queries`). A run's
document is the project's main file for the run's revision.
"""

import uuid
from collections.abc import Collection

from pydantic import BaseModel
from sqlalchemy import and_, case, func, literal, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement
from sqlmodel import col

from lib.models.file import File, FileRole
from lib.models.workflow_run import WorkflowRun, WorkflowRunStatus
from lib.services.admin_dashboard.failure_grouping import (
    CHARACTERS_PER_PAGE,
    NO_TEXT_LABEL,
    SIZE_BUCKETS,
)
from lib.services.admin_dashboard.failure_models import DashboardSizeBucket
from lib.services.admin_dashboard.queries import (
    _in_current,
    _run_owner_not_ignored,
)
from lib.services.admin_dashboard.window import DashboardWindow


def _size_bucket_index(characters: ColumnElement[int]) -> ColumnElement[int]:
    """Index into `SIZE_BUCKETS`, or -1 for a run whose document has no text."""
    pages = func.ceil(characters / literal(float(CHARACTERS_PER_PAGE)))
    whens: list[tuple[ColumnElement[bool], int]] = [
        (func.coalesce(characters, 0) == 0, -1)
    ]
    for index, bucket in enumerate(SIZE_BUCKETS):
        if bucket.max_pages is not None:
            whens.append((pages < bucket.max_pages, index))
    return case(*whens, else_=len(SIZE_BUCKETS) - 1)


class SizeBreakdowns(BaseModel):
    """The size breakdown over every run, and over each workflow type's runs."""

    overall: list[DashboardSizeBucket]
    by_workflow: dict[str, list[DashboardSizeBucket]]


async def get_size_buckets(
    session: AsyncSession,
    window: DashboardWindow,
    ignored_user_ids: Collection[uuid.UUID] = (),
) -> SizeBreakdowns:
    """Every run in the window by its document's size, and how many failed,
    over all runs and per workflow type.

    Each document's length is measured once, in a materialized CTE: a project
    is reviewed by many runs, and reading a long document's text once per run
    would multiply the cost of the widest windows.
    """
    runs = (
        select(
            col(WorkflowRun.project_id).label("project_id"),
            col(WorkflowRun.revision).label("revision"),
            col(WorkflowRun.status).label("status"),
            col(WorkflowRun.type).label("type"),
        )
        .where(
            _in_current(window, col(WorkflowRun.created_at)),
            _run_owner_not_ignored(ignored_user_ids),
        )
        .cte("window_runs")
    )
    documents = (
        select(
            col(File.project_id).label("project_id"),
            col(File.revision).label("revision"),
            func.length(col(File.markdown)).label("characters"),
        )
        .where(
            col(File.role) == FileRole.MAIN,
            col(File.project_id).in_(select(runs.c.project_id).distinct()),
        )
        .cte("window_documents")
        .prefix_with("MATERIALIZED")
    )
    bucket = _size_bucket_index(documents.c.characters).label("bucket")
    stmt = (
        select(
            runs.c.type,
            bucket,
            func.count(),
            func.count(case((runs.c.status == WorkflowRunStatus.FAILED, 1))),
        )
        .select_from(runs)
        .outerjoin(
            documents,
            and_(
                documents.c.project_id == runs.c.project_id,
                documents.c.revision == runs.c.revision,
            ),
        )
        .group_by(runs.c.type, bucket)
    )
    overall: dict[int, tuple[int, int]] = {}
    by_workflow: dict[str, dict[int, tuple[int, int]]] = {}
    for workflow_type, index, run_count, failed in (await session.execute(stmt)).all():
        index, run_count, failed = int(index), int(run_count), int(failed)
        by_workflow.setdefault(str(workflow_type), {})[index] = (run_count, failed)
        total_runs, total_failed = overall.get(index, (0, 0))
        overall[index] = (total_runs + run_count, total_failed + failed)
    return SizeBreakdowns(
        overall=_bucket_rows(overall),
        by_workflow={
            workflow_type: _bucket_rows(counts)
            for workflow_type, counts in by_workflow.items()
        },
    )


def _bucket_rows(counts: dict[int, tuple[int, int]]) -> list[DashboardSizeBucket]:
    """Every bucket in order, empty ones included, then runs without text."""
    rows = [
        DashboardSizeBucket(
            label=bucket.label,
            min_pages=bucket.min_pages,
            max_pages=bucket.max_pages,
            runs=counts.get(index, (0, 0))[0],
            failed=counts.get(index, (0, 0))[1],
        )
        for index, bucket in enumerate(SIZE_BUCKETS)
    ]
    runs, failed = counts.get(-1, (0, 0))
    rows.append(
        DashboardSizeBucket(
            label=NO_TEXT_LABEL,
            min_pages=None,
            max_pages=None,
            runs=runs,
            failed=failed,
        )
    )
    return rows
