"""The size breakdown and the page estimate agree at every bucket edge.

Pages are estimated twice: in SQL, where `size_queries` buckets every run, and
in Python, where `estimate_pages` labels a listed run "≈N pages". If the two
drift apart, a run listed at 20 pages is counted under 20. Each case sits one
character either side of an edge.

Integration tests share one database and run in parallel, so the fixture's runs
sit at a timestamp of their own and are read over a window a few milliseconds
wide around it (see test_admin_dashboard_failures.py).
"""

import random
import uuid
from collections import Counter
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import pytest
import pytest_asyncio
from sqlalchemy import delete
from sqlmodel import col

from lib.config.database import get_async_db_session
from lib.models.file import File, FileRole
from lib.models.project import Project
from lib.models.user import User, UserRole
from lib.models.workflow_run import (
    WorkflowRun,
    WorkflowRunFailureReason,
    WorkflowRunStatus,
)
from lib.services.admin_dashboard import failure_queries, size_queries
from lib.services.admin_dashboard.failure_grouping import (
    CHARACTERS_PER_PAGE,
    NO_TEXT_LABEL,
    SIZE_BUCKETS,
)
from lib.services.admin_dashboard.models import ActivityGranularity
from lib.services.admin_dashboard.window import DashboardWindow
from lib.workflows.models import WorkflowRunType

SLUG = WorkflowRunType.FIGURES_TABLES_CHECK.value

# The window that holds only the fixture's runs, and their ids.
EdgeRuns = tuple[DashboardWindow, list[uuid.UUID]]


def _either_side(pages: int) -> tuple[int, int]:
    """The longest text still short of `pages` pages, and one character more.

    For the first bucket that is no text at all against a single character:
    the edge between "No document text" and "Under 20 pages".
    """
    last_below = max(pages - 1, 0) * CHARACTERS_PER_PAGE
    return last_below, last_below + 1


DOCUMENT_LENGTHS = [
    length for bucket in SIZE_BUCKETS for length in _either_side(bucket.min_pages)
]


def _bucket_label(pages: int | None) -> str:
    """The bucket a page estimate belongs to, by the same rule the UI shows."""
    if pages is None:
        return NO_TEXT_LABEL
    return next(
        bucket.label
        for bucket in SIZE_BUCKETS
        if bucket.min_pages <= pages
        and (bucket.max_pages is None or pages < bucket.max_pages)
    )


@pytest_asyncio.fixture
async def edge_runs() -> AsyncIterator[EdgeRuns]:
    """One user, and per document length one project with one failed run."""
    tag = uuid.uuid4().hex[:12]
    base = (
        datetime.now(UTC)
        - timedelta(days=240)
        - timedelta(milliseconds=random.randrange(30 * 24 * 3600 * 1000))
    )
    user = User(
        id=uuid.uuid4(),
        email=f"size-edges-{tag}@example.com",
        name=f"Size edges {tag}",
        role=UserRole.USER,
        show_experimental_features=False,
    )
    projects, documents, runs = [], [], []
    for index, length in enumerate(DOCUMENT_LENGTHS):
        project = Project(id=uuid.uuid4(), title=f"Edge {tag} {index}", user_id=user.id)
        projects.append(project)
        documents.append(
            File(
                id=uuid.uuid4(),
                project_id=project.id,
                file_name=f"edge-{tag}-{index}.md",
                file_path=f"uploads/edge-{tag}-{index}.md",
                file_type="text/markdown",
                file_size=length,
                content_hash=f"{tag}-{index}",
                role=FileRole.MAIN,
                revision=1,
                markdown="x" * length,
            )
        )
        created_at = base + timedelta(milliseconds=index)
        runs.append(
            WorkflowRun(
                id=uuid.uuid4(),
                project_id=project.id,
                type=SLUG,  # type: ignore[arg-type]  # the column is a plain string
                langgraph_thread_id=str(uuid.uuid4()),
                status=WorkflowRunStatus.FAILED,
                created_at=created_at,
                last_updated_at=created_at,
                completed_at=created_at,
                failure_reason=WorkflowRunFailureReason.UNHANDLED_EXCEPTION,
                failure_message="Edge case",
                revision=1,
            )
        )

    async with get_async_db_session() as session:
        session.add(user)
        await session.commit()
        session.add_all(projects)
        await session.commit()
        session.add_all(documents)
        session.add_all(runs)
        await session.commit()

    yield (
        DashboardWindow(
            days=1,
            start=base - timedelta(milliseconds=1),
            end=base + timedelta(milliseconds=len(runs) + 1),
            previous_start=base - timedelta(days=1),
            granularity=ActivityGranularity.DAY,
        ),
        [run.id for run in runs],
    )

    async with get_async_db_session() as session:
        project_ids = [project.id for project in projects]
        await session.execute(
            delete(WorkflowRun).where(col(WorkflowRun.project_id).in_(project_ids))
        )
        await session.execute(
            delete(File).where(col(File.id).in_([d.id for d in documents]))
        )
        await session.execute(delete(Project).where(col(Project.id).in_(project_ids)))
        await session.execute(delete(User).where(col(User.id) == user.id))
        await session.commit()


@pytest.mark.asyncio
async def test_listed_pages_and_size_buckets_agree_at_every_edge(
    edge_runs: EdgeRuns,
) -> None:
    window, run_ids = edge_runs

    async with get_async_db_session() as session:
        breakdowns = await size_queries.get_size_buckets(session, window)
        listed = await failure_queries.get_failed_run_details(session, run_ids)

    assert len(listed) == len(DOCUMENT_LENGTHS)
    labels_from_pages = Counter(_bucket_label(run.estimated_pages) for run in listed)
    labels_from_sql = Counter(
        {bucket.label: bucket.failed for bucket in breakdowns.overall if bucket.failed}
    )
    assert labels_from_sql == labels_from_pages


@pytest.mark.asyncio
async def test_an_edge_starts_one_character_past_a_full_page(
    edge_runs: EdgeRuns,
) -> None:
    """19 full pages of text is under 20 pages; one more character starts page 20."""
    window, _ = edge_runs

    async with get_async_db_session() as session:
        breakdowns = await size_queries.get_size_buckets(session, window)

    assert {bucket.label: bucket.runs for bucket in breakdowns.overall} == {
        "Under 20 pages": 2,
        "20–99 pages": 2,
        "100–199 pages": 2,
        "200 pages or more": 1,
        "No document text": 1,
    }
