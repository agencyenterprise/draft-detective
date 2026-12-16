"""Integration tests for the dashboard's failure detail.

Integration tests share one database and run in parallel, and every worker
imports this module, so each fixture places its runs at a timestamp of its own:
a random offset in a 30-day span about 200 days back. The queries are read over
a window a few milliseconds wide around it, which only that fixture's runs fall
in, so the assertions can be exact.
"""

import random
import uuid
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
from lib.services.admin_dashboard.failure_grouping import CHARACTERS_PER_PAGE
from lib.services.admin_dashboard.failure_models import DashboardSizeBucket
from lib.services.admin_dashboard.models import ActivityGranularity
from lib.services.admin_dashboard.service import get_dashboard_failed_runs
from lib.services.admin_dashboard.window import DashboardWindow
from lib.workflows.models import WorkflowRunType

SLUG = WorkflowRunType.FIGURES_TABLES_CHECK.value
LONG_DOCUMENT_PAGES = 250


def _run(
    project_id: uuid.UUID,
    status: WorkflowRunStatus,
    created_at: datetime,
    message: str | None = None,
) -> WorkflowRun:
    failed = status == WorkflowRunStatus.FAILED
    return WorkflowRun(
        id=uuid.uuid4(),
        project_id=project_id,
        type=SLUG,  # type: ignore[arg-type]  # the column is a plain string
        langgraph_thread_id=str(uuid.uuid4()),
        status=status,
        created_at=created_at,
        last_updated_at=created_at,
        started_at=created_at,
        completed_at=created_at + timedelta(minutes=2),
        failure_reason=(
            WorkflowRunFailureReason.UNHANDLED_EXCEPTION if failed else None
        ),
        failure_message=message,
        revision=1,
    )


class _Fixture:
    def __init__(
        self,
        user: User,
        base: datetime,
        message: str,
        long_failure: WorkflowRun,
        no_text_failure: WorkflowRun,
    ):
        self.user = user
        self.base = base
        self.message = message
        self.long_failure = long_failure
        self.no_text_failure = no_text_failure

    @property
    def window(self) -> DashboardWindow:
        """Only this fixture's runs: they sit at `base` + 0, 1 and 2 ms."""
        return DashboardWindow(
            days=1,
            start=self.base - timedelta(milliseconds=1),
            end=self.base + timedelta(milliseconds=3),
            previous_start=self.base - timedelta(days=1),
            granularity=ActivityGranularity.DAY,
        )


@pytest_asyncio.fixture
async def failure_data():
    """A user with a 250-page document (one failed and one completed run on it)
    and a project with no document text (one failed run)."""
    tag = uuid.uuid4().hex[:12]
    base = (
        datetime.now(UTC)
        - timedelta(days=200)
        - timedelta(milliseconds=random.randrange(30 * 24 * 3600 * 1000))
    )
    # Letters only, so the signature keeps it and the cause is this fixture's own.
    message = f"Gateway exploded on {''.join(chr(97 + int(c, 16)) for c in tag)}"
    user = User(
        id=uuid.uuid4(),
        email=f"failures-{tag}@example.com",
        name=f"Failures {tag}",
        role=UserRole.USER,
        show_experimental_features=False,
    )
    long_project = Project(id=uuid.uuid4(), title=f"Long {tag}", user_id=user.id)
    empty_project = Project(id=uuid.uuid4(), title=f"Empty {tag}", user_id=user.id)
    document = File(
        id=uuid.uuid4(),
        project_id=long_project.id,
        file_name=f"long-{tag}.pdf",
        file_path=f"uploads/long-{tag}.pdf",
        file_type="application/pdf",
        file_size=1_234_567,
        content_hash=tag,
        role=FileRole.MAIN,
        revision=1,
        markdown="x" * (CHARACTERS_PER_PAGE * LONG_DOCUMENT_PAGES),
    )
    long_failure = _run(
        long_project.id,
        WorkflowRunStatus.FAILED,
        base,
        f"{message}\nTraceback (most recent call last): ...",
    )
    no_text_failure = _run(
        empty_project.id,
        WorkflowRunStatus.FAILED,
        base + timedelta(milliseconds=2),
    )
    runs = [
        long_failure,
        _run(
            long_project.id,
            WorkflowRunStatus.COMPLETED,
            base + timedelta(milliseconds=1),
        ),
        no_text_failure,
    ]

    async with get_async_db_session() as session:
        session.add(user)
        await session.commit()
        session.add_all([long_project, empty_project])
        await session.commit()
        session.add(document)
        session.add_all(runs)
        await session.commit()

    yield _Fixture(user, base, message, long_failure, no_text_failure)

    async with get_async_db_session() as session:
        project_ids = [long_project.id, empty_project.id]
        await session.execute(
            delete(WorkflowRun).where(col(WorkflowRun.project_id).in_(project_ids))
        )
        await session.execute(delete(File).where(col(File.id) == document.id))
        await session.execute(delete(Project).where(col(Project.id).in_(project_ids)))
        await session.execute(delete(User).where(col(User.id) == user.id))
        await session.commit()


@pytest.mark.asyncio
async def test_failed_runs_are_counted_and_read_newest_first(failure_data):
    async with get_async_db_session() as session:
        total = await failure_queries.count_failed_runs(session, failure_data.window)
        rows = await failure_queries.get_failure_rows(session, failure_data.window)

    assert total == 2
    assert [row.run_id for row in rows] == [
        failure_data.no_text_failure.id,
        failure_data.long_failure.id,
    ]


@pytest.mark.asyncio
async def test_a_failed_run_carries_its_cause_owner_and_document(failure_data):
    async with get_async_db_session() as session:
        (run,) = await failure_queries.get_failed_run_details(
            session, [failure_data.long_failure.id]
        )

    assert run.reason == WorkflowRunFailureReason.UNHANDLED_EXCEPTION
    assert run.signature == failure_data.message
    assert run.user_email == failure_data.user.email
    assert run.document_type == "application/pdf"
    assert run.document_bytes == 1_234_567
    assert run.estimated_pages == LONG_DOCUMENT_PAGES


@pytest.mark.asyncio
async def test_a_run_without_document_text_has_no_size(failure_data):
    async with get_async_db_session() as session:
        (run,) = await failure_queries.get_failed_run_details(
            session, [failure_data.no_text_failure.id]
        )

    assert run.document_characters is None
    assert run.estimated_pages is None


@pytest.mark.asyncio
async def test_ignoring_the_user_removes_their_failures(failure_data):
    ignored = [failure_data.user.id]
    async with get_async_db_session() as session:
        total = await failure_queries.count_failed_runs(
            session, failure_data.window, ignored
        )
        rows = await failure_queries.get_failure_rows(
            session, failure_data.window, ignored
        )

    assert total == 0
    assert rows == []


@pytest.mark.asyncio
async def test_a_cause_lists_its_own_runs_however_old(failure_data):
    """Its runs are about 200 days old: far behind any newest-first page."""
    async with get_async_db_session() as session:
        rows = await failure_queries.get_failure_rows(session, failure_data.window)
    (run,) = [row for row in rows if row.run_id == failure_data.long_failure.id]

    response = await get_dashboard_failed_runs(
        days=365, workflow_type=SLUG, cause_key=run.cause_key
    )

    assert response.matching == 1
    assert [listed.run_id for listed in response.runs] == [failure_data.long_failure.id]


@pytest.mark.asyncio
async def test_size_buckets_place_runs_by_their_document(failure_data):
    async with get_async_db_session() as session:
        breakdowns = await size_queries.get_size_buckets(session, failure_data.window)

    expected = {
        "Under 20 pages": (0, 0),
        "20–99 pages": (0, 0),
        "100–199 pages": (0, 0),
        "200 pages or more": (2, 1),
        "No document text": (1, 1),
    }
    assert _counts(breakdowns.overall) == expected
    # Every fixture run is of one type, so its breakdown is the whole one.
    assert list(breakdowns.by_workflow) == [SLUG]
    assert _counts(breakdowns.by_workflow[SLUG]) == expected


def _counts(buckets: list[DashboardSizeBucket]) -> dict[str, tuple[int, int]]:
    return {bucket.label: (bucket.runs, bucket.failed) for bucket in buckets}
