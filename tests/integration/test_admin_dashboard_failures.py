"""Integration tests for the dashboard's failure detail.

The failed-run list is filtered to this fixture's runs. The size buckets count
every run in a window, and other tests insert runs in parallel, so they are
read over a window one second wide around this fixture's runs, placed at an
offset no other test uses.
"""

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
from lib.services.admin_dashboard import failure_queries
from lib.services.admin_dashboard.failure_grouping import CHARACTERS_PER_PAGE
from lib.services.admin_dashboard.failure_models import (
    DashboardFailuresResponse,
    DashboardSizeBucket,
)
from lib.services.admin_dashboard.models import ActivityGranularity
from lib.services.admin_dashboard.service import get_dashboard_failures
from lib.services.admin_dashboard.window import DashboardWindow
from lib.workflows.models import WorkflowRunType

NOW = datetime.now(UTC)
# Every run of the fixture sits within a second of this.
BASE = NOW - timedelta(hours=5, minutes=13, seconds=7)
SLUG = WorkflowRunType.FIGURES_TABLES_CHECK.value
LONG_DOCUMENT_PAGES = 250
GATEWAY_ERROR = (
    "Gateway returned 502 for run 41\nTraceback (most recent call last): ..."
)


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
        self, user: User, long_failure: WorkflowRun, no_text_failure: WorkflowRun
    ):
        self.user = user
        self.long_failure = long_failure
        self.no_text_failure = no_text_failure


@pytest_asyncio.fixture
async def failure_data():
    """A user with a 250-page document (one failed and one completed run on it)
    and a project with no document text (one failed run)."""
    tag = uuid.uuid4().hex[:12]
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
        BASE,
        GATEWAY_ERROR,
    )
    no_text_failure = _run(
        empty_project.id, WorkflowRunStatus.FAILED, BASE + timedelta(milliseconds=2)
    )
    runs = [
        long_failure,
        _run(
            long_project.id,
            WorkflowRunStatus.COMPLETED,
            BASE + timedelta(milliseconds=1),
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

    yield _Fixture(user, long_failure, no_text_failure)

    async with get_async_db_session() as session:
        project_ids = [long_project.id, empty_project.id]
        await session.execute(
            delete(WorkflowRun).where(col(WorkflowRun.project_id).in_(project_ids))
        )
        await session.execute(delete(File).where(col(File.id) == document.id))
        await session.execute(delete(Project).where(col(Project.id).in_(project_ids)))
        await session.execute(delete(User).where(col(User.id) == user.id))
        await session.commit()


def _ours(response: DashboardFailuresResponse, fixture: _Fixture) -> dict:
    ids = {fixture.long_failure.id, fixture.no_text_failure.id}
    return {run.run_id: run for run in response.runs if run.run_id in ids}


@pytest.mark.asyncio
async def test_a_failed_run_carries_its_cause_owner_and_document(failure_data):
    response = await get_dashboard_failures(1)

    run = _ours(response, failure_data)[failure_data.long_failure.id]
    assert run.reason == WorkflowRunFailureReason.UNHANDLED_EXCEPTION
    assert run.message == GATEWAY_ERROR
    assert run.signature == "Gateway returned <n> for run <n>"
    assert run.user_email == failure_data.user.email
    assert run.document_type == "application/pdf"
    assert run.document_bytes == 1_234_567
    assert run.estimated_pages == LONG_DOCUMENT_PAGES


@pytest.mark.asyncio
async def test_a_run_without_document_text_has_no_size(failure_data):
    response = await get_dashboard_failures(1)

    run = _ours(response, failure_data)[failure_data.no_text_failure.id]
    assert run.document_characters is None
    assert run.estimated_pages is None


@pytest.mark.asyncio
async def test_failed_runs_are_newest_first(failure_data):
    response = await get_dashboard_failures(1)

    order = [run.run_id for run in response.runs]
    assert order.index(failure_data.no_text_failure.id) < order.index(
        failure_data.long_failure.id
    )


@pytest.mark.asyncio
async def test_the_cause_counts_the_run_under_its_workflow(failure_data):
    response = await get_dashboard_failures(1)

    cause = next(
        cause
        for cause in response.causes
        if cause.signature == "Gateway returned <n> for run <n>"
    )
    assert cause.workflow_counts.get(SLUG, 0) >= 1


@pytest.mark.asyncio
async def test_ignoring_the_user_removes_their_failures(failure_data):
    response = await get_dashboard_failures(1, [failure_data.user.id])

    assert _ours(response, failure_data) == {}


@pytest.mark.asyncio
async def test_size_buckets_place_runs_by_their_document(failure_data):
    window = DashboardWindow(
        days=1,
        start=BASE - timedelta(milliseconds=1),
        end=BASE + timedelta(seconds=1),
        previous_start=BASE - timedelta(days=1),
        granularity=ActivityGranularity.DAY,
    )

    async with get_async_db_session() as session:
        breakdowns = await failure_queries.get_size_buckets(session, window)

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
