"""Integration tests for workflow progress service."""

import uuid
from datetime import UTC, datetime

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlmodel import col

from lib.config.database import get_async_db_session
from lib.models.project import Project
from lib.models.workflow_progress import ProgressLevel, WorkflowProgress
from lib.models.workflow_run import WorkflowRun, WorkflowRunStatus, WorkflowRunType
from lib.services.workflow_runs.progress import (
    cancel_workflow_progress,
    get_or_create_progress,
    get_project_workflow_progress,
    increment_and_complete_if_done,
    update_progress,
)
from lib.services.workflow_runs.service import cancel_workflow_run
from tests.integration.workflow_runs.queue_support import Seeder


@pytest_asyncio.fixture
async def project_id():
    """Create a test project and yield its UUID."""
    pid = uuid.uuid4()
    async with get_async_db_session() as session:
        session.add(Project(id=pid, title="Test Project"))
        await session.commit()

    yield pid

    async with get_async_db_session() as session:
        stmt = select(Project).where(col(Project.id) == pid)
        project = (await session.execute(stmt)).scalar_one_or_none()
        if project:
            await session.delete(project)
            await session.commit()


@pytest_asyncio.fixture
async def workflow_run_id(project_id):
    """Create a test workflow run with a real DB entry."""
    run_id = uuid.uuid4()

    async with get_async_db_session() as session:
        session.add(
            WorkflowRun(
                id=run_id,
                langgraph_thread_id=str(uuid.uuid4()),
                project_id=project_id,
                type=WorkflowRunType.DOCUMENT_PROCESSING,
                status=WorkflowRunStatus.RUNNING,
            )
        )
        await session.commit()

    yield run_id

    # Cleanup: delete the workflow run (will cascade to progress entries)
    async with get_async_db_session() as session:
        stmt = select(WorkflowRun).where(col(WorkflowRun.id) == run_id)
        run = (await session.execute(stmt)).scalar_one_or_none()
        if run:
            await session.delete(run)
            await session.commit()


async def _start_progress(
    workflow_run_id: uuid.UUID,
    name: str,
    level: ProgressLevel,
    total_steps: int = 0,
) -> uuid.UUID:
    """Insert a started progress entry, as a workflow node would."""
    async with get_async_db_session() as session:
        progress = WorkflowProgress(
            workflow_run_id=workflow_run_id,
            name=name,
            level=level,
            total_steps=total_steps,
            started_at=datetime.utcnow(),
        )
        session.add(progress)
        await session.commit()
        await session.refresh(progress)
        return progress.id


async def _complete_progress(progress_id: uuid.UUID) -> None:
    """Stamp a progress entry as completed."""
    async with get_async_db_session() as session:
        progress = await session.get(WorkflowProgress, progress_id)
        assert progress is not None
        progress.completed_at = datetime.utcnow()
        await session.commit()


async def _progress_for(workflow_run_id: uuid.UUID) -> list[WorkflowProgress]:
    """Read a run's progress entries in creation order."""
    async with get_async_db_session() as session:
        stmt = (
            select(WorkflowProgress)
            .where(col(WorkflowProgress.workflow_run_id) == workflow_run_id)
            .order_by(col(WorkflowProgress.created_at))
        )
        return list((await session.execute(stmt)).scalars().all())


@pytest.mark.asyncio
async def test_update_progress_steps(workflow_run_id):
    """Test updating progress step counters."""
    # Create progress entry
    progress_id = await _start_progress(
        workflow_run_id=workflow_run_id,
        name="Test Task",
        level=ProgressLevel.TASK,
        total_steps=100,
    )

    # Update current step
    await update_progress(progress_id, current_step=50)

    # Verify update
    progress_list = await _progress_for(workflow_run_id)
    progress = progress_list[0]
    assert progress.current_step == 50
    assert progress.total_steps == 100

    # Update total steps
    await update_progress(progress_id, total_steps=150)

    progress_list = await _progress_for(workflow_run_id)
    progress = progress_list[0]
    assert progress.current_step == 50
    assert progress.total_steps == 150


@pytest.mark.asyncio
async def test_get_or_create_progress_creates_new(workflow_run_id):
    """Test get_or_create_progress creates a new entry when none exists."""
    progress_id = await get_or_create_progress(
        workflow_run_id=workflow_run_id,
        name="New Parallel Node",
        level=ProgressLevel.NODE,
    )

    assert progress_id is not None
    assert isinstance(progress_id, uuid.UUID)

    # Verify it was created with total_steps=1
    progress_list = await _progress_for(workflow_run_id)
    assert len(progress_list) == 1

    progress = progress_list[0]
    assert progress.name == "New Parallel Node"
    assert progress.level == ProgressLevel.NODE
    assert progress.total_steps == 1
    assert progress.current_step == 0
    assert progress.started_at is not None
    assert progress.completed_at is None


@pytest.mark.asyncio
async def test_get_or_create_progress_joins_existing(workflow_run_id):
    """Test get_or_create_progress joins existing active entry with same name."""
    # First call creates the entry
    progress_id_1 = await get_or_create_progress(
        workflow_run_id=workflow_run_id,
        name="Parallel Node",
        level=ProgressLevel.NODE,
    )

    # Second call should join the existing entry
    progress_id_2 = await get_or_create_progress(
        workflow_run_id=workflow_run_id,
        name="Parallel Node",
        level=ProgressLevel.NODE,
    )

    # Third call should also join
    progress_id_3 = await get_or_create_progress(
        workflow_run_id=workflow_run_id,
        name="Parallel Node",
        level=ProgressLevel.NODE,
    )

    # All should return the same progress_id
    assert progress_id_1 == progress_id_2 == progress_id_3

    # Verify only one entry was created with total_steps=3
    progress_list = await _progress_for(workflow_run_id)
    assert len(progress_list) == 1

    progress = progress_list[0]
    assert progress.name == "Parallel Node"
    assert progress.total_steps == 3
    assert progress.current_step == 0


@pytest.mark.asyncio
async def test_get_or_create_progress_different_names(workflow_run_id):
    """Test get_or_create_progress creates separate entries for different names."""
    progress_id_a = await get_or_create_progress(
        workflow_run_id=workflow_run_id,
        name="Node A",
        level=ProgressLevel.NODE,
    )

    progress_id_b = await get_or_create_progress(
        workflow_run_id=workflow_run_id,
        name="Node B",
        level=ProgressLevel.NODE,
    )

    # Should be different progress entries
    assert progress_id_a != progress_id_b

    # Verify two entries were created
    progress_list = await _progress_for(workflow_run_id)
    assert len(progress_list) == 2


@pytest.mark.asyncio
async def test_get_or_create_progress_ignores_completed(workflow_run_id):
    """Test get_or_create_progress creates new entry if existing one is completed."""
    # Create and complete an entry
    progress_id_1 = await get_or_create_progress(
        workflow_run_id=workflow_run_id,
        name="Completable Node",
        level=ProgressLevel.NODE,
    )
    await _complete_progress(progress_id_1)

    # Now get_or_create should create a new entry (not join the completed one)
    progress_id_2 = await get_or_create_progress(
        workflow_run_id=workflow_run_id,
        name="Completable Node",
        level=ProgressLevel.NODE,
    )

    # Should be different progress entries
    assert progress_id_1 != progress_id_2

    # Verify two entries exist
    progress_list = await _progress_for(workflow_run_id)
    assert len(progress_list) == 2


@pytest.mark.asyncio
async def test_increment_and_complete_if_done_increments(workflow_run_id):
    """Test increment_and_complete_if_done increments current_step."""
    # Create entry with total_steps=3
    progress_id = await get_or_create_progress(
        workflow_run_id=workflow_run_id,
        name="Test Node",
        level=ProgressLevel.NODE,
    )
    # Join twice more to get total_steps=3
    await get_or_create_progress(
        workflow_run_id=workflow_run_id,
        name="Test Node",
        level=ProgressLevel.NODE,
    )
    await get_or_create_progress(
        workflow_run_id=workflow_run_id,
        name="Test Node",
        level=ProgressLevel.NODE,
    )

    # First increment
    completed = await increment_and_complete_if_done(progress_id)
    assert completed is False

    progress_list = await _progress_for(workflow_run_id)
    progress = progress_list[0]
    assert progress.current_step == 1
    assert progress.completed_at is None

    # Second increment
    completed = await increment_and_complete_if_done(progress_id)
    assert completed is False

    progress_list = await _progress_for(workflow_run_id)
    progress = progress_list[0]
    assert progress.current_step == 2
    assert progress.completed_at is None


@pytest.mark.asyncio
async def test_increment_and_complete_if_done_completes(workflow_run_id):
    """Test increment_and_complete_if_done completes when current >= total."""
    # Create entry with total_steps=2
    progress_id = await get_or_create_progress(
        workflow_run_id=workflow_run_id,
        name="Test Node",
        level=ProgressLevel.NODE,
    )
    await get_or_create_progress(
        workflow_run_id=workflow_run_id,
        name="Test Node",
        level=ProgressLevel.NODE,
    )

    # First increment - should not complete
    completed = await increment_and_complete_if_done(progress_id)
    assert completed is False

    # Second increment - should complete
    completed = await increment_and_complete_if_done(progress_id)
    assert completed is True

    # Verify completion
    progress_list = await _progress_for(workflow_run_id)
    progress = progress_list[0]
    assert progress.current_step == 2
    assert progress.total_steps == 2
    assert progress.completed_at is not None
    assert progress.status == "completed"


@pytest.mark.asyncio
async def test_increment_and_complete_single_step(workflow_run_id):
    """Test increment_and_complete_if_done works for single-step progress."""
    # Create entry with total_steps=1
    progress_id = await get_or_create_progress(
        workflow_run_id=workflow_run_id,
        name="Single Step Node",
        level=ProgressLevel.NODE,
    )

    # Should complete on first increment
    completed = await increment_and_complete_if_done(progress_id)
    assert completed is True

    # Verify completion
    progress_list = await _progress_for(workflow_run_id)
    progress = progress_list[0]
    assert progress.current_step == 1
    assert progress.total_steps == 1
    assert progress.completed_at is not None
    assert progress.status == "completed"


@pytest.mark.asyncio
async def test_increment_and_complete_nonexistent_progress():
    """Test increment_and_complete_if_done handles nonexistent progress gracefully."""
    fake_id = uuid.uuid4()
    completed = await increment_and_complete_if_done(fake_id)
    assert completed is False


# ---------------------------------------------------------------------------
# cancel_workflow_progress
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_cancel_workflow_progress_completes_incomplete_entries(
    workflow_run_id, project_id
):
    """All incomplete progress entries are stamped with completed_at."""
    await _start_progress(
        workflow_run_id=workflow_run_id,
        name="Node A",
        level=ProgressLevel.NODE,
        total_steps=5,
    )
    await _start_progress(
        workflow_run_id=workflow_run_id,
        name="Node B",
        level=ProgressLevel.NODE,
        total_steps=3,
    )

    await cancel_workflow_progress(
        project_id, WorkflowRunType.DOCUMENT_PROCESSING, workflow_run_id
    )

    entries = await _progress_for(workflow_run_id)
    assert len(entries) == 2
    for entry in entries:
        assert entry.completed_at is not None, (
            f"Entry {entry.name!r} should have completed_at set"
        )


@pytest.mark.asyncio
async def test_cancel_workflow_progress_is_noop_when_all_already_complete(
    workflow_run_id, project_id
):
    """If all entries are already complete, cancel_workflow_progress does not raise."""
    progress_id = await _start_progress(
        workflow_run_id=workflow_run_id,
        name="Done Node",
        level=ProgressLevel.NODE,
        total_steps=1,
    )
    await _complete_progress(progress_id)

    # Should not raise even though there's nothing left to complete
    await cancel_workflow_progress(
        project_id, WorkflowRunType.DOCUMENT_PROCESSING, workflow_run_id
    )

    entries = await _progress_for(workflow_run_id)
    assert entries[0].completed_at is not None


@pytest.mark.asyncio
async def test_cancel_workflow_progress_does_not_affect_different_type(
    workflow_run_id, project_id
):
    """Entries from a run with a different workflow type are not touched."""
    other_run_id = uuid.uuid4()
    async with get_async_db_session() as session:
        session.add(
            WorkflowRun(
                id=other_run_id,
                langgraph_thread_id=str(uuid.uuid4()),
                project_id=project_id,
                type=WorkflowRunType.REFERENCE_EXTRACTION,
                status=WorkflowRunStatus.RUNNING,
            )
        )
        await session.commit()

    try:
        await _start_progress(
            workflow_run_id=workflow_run_id,
            name="Target Node",
            level=ProgressLevel.NODE,
            total_steps=2,
        )
        await _start_progress(
            workflow_run_id=other_run_id,
            name="Other Node",
            level=ProgressLevel.NODE,
            total_steps=2,
        )

        await cancel_workflow_progress(
            project_id, WorkflowRunType.DOCUMENT_PROCESSING, workflow_run_id
        )

        target_entries = await _progress_for(workflow_run_id)
        other_entries = await _progress_for(other_run_id)

        assert target_entries[0].completed_at is not None
        assert other_entries[0].completed_at is None
    finally:
        async with get_async_db_session() as session:
            stmt = select(WorkflowRun).where(col(WorkflowRun.id) == other_run_id)
            run = (await session.execute(stmt)).scalar_one_or_none()
            if run:
                await session.delete(run)
                await session.commit()


@pytest.mark.asyncio
async def test_cancel_workflow_progress_clears_stuck_progress_from_previous_runs(
    project_id,
):
    """Incomplete entries from an older run of the same project+type are also cancelled."""
    previous_run_id = uuid.uuid4()
    current_run_id = uuid.uuid4()

    async with get_async_db_session() as session:
        # The previous run ended without closing its progress; a type has
        # only one RUNNING run at a time.
        for run_id, status in (
            (previous_run_id, WorkflowRunStatus.FAILED),
            (current_run_id, WorkflowRunStatus.RUNNING),
        ):
            session.add(
                WorkflowRun(
                    id=run_id,
                    langgraph_thread_id=str(uuid.uuid4()),
                    project_id=project_id,
                    type=WorkflowRunType.RECOMMENDATION_CHECK,
                    status=status,
                )
            )
        await session.commit()

    try:
        await _start_progress(
            workflow_run_id=previous_run_id,
            name="Stuck Node",
            level=ProgressLevel.NODE,
            total_steps=3,
        )
        await _start_progress(
            workflow_run_id=current_run_id,
            name="Active Node",
            level=ProgressLevel.NODE,
            total_steps=2,
        )

        await cancel_workflow_progress(
            project_id, WorkflowRunType.RECOMMENDATION_CHECK, current_run_id
        )

        previous_entries = await _progress_for(previous_run_id)
        current_entries = await _progress_for(current_run_id)

        assert previous_entries[0].completed_at is not None, (
            "Stuck entry from previous run should be cleared"
        )
        assert current_entries[0].completed_at is not None, (
            "Entry from current run should be cleared"
        )
    finally:
        async with get_async_db_session() as session:
            for run_id in (previous_run_id, current_run_id):
                stmt = select(WorkflowRun).where(col(WorkflowRun.id) == run_id)
                run = (await session.execute(stmt)).scalar_one_or_none()
                if run:
                    await session.delete(run)
            await session.commit()


@pytest.mark.asyncio
async def test_ending_a_queued_run_leaves_the_running_runs_progress_open(seeder):
    """Cancelling a run queued behind a running one of its type keeps that run's progress."""
    running = await seeder.run(WorkflowRunStatus.RUNNING, 5)
    queued = await seeder.run(WorkflowRunStatus.PENDING, 1)
    await _start_progress(
        uuid.UUID(running), "Download", ProgressLevel.NODE, total_steps=4
    )

    await cancel_workflow_run(queued, str(seeder.project_id))

    assert await seeder.status(running) == WorkflowRunStatus.RUNNING
    entries = await _progress_for(uuid.UUID(running))
    assert entries[0].completed_at is None


@pytest.mark.asyncio
async def test_cancel_workflow_progress_for_one_run_leaves_its_siblings(
    seeder: Seeder,
) -> None:
    """Independent runs of a type go side by side: ending one must not close
    the progress of the others, which are still working."""
    ended_run, sibling_run = [
        uuid.UUID(
            await seeder.run(
                WorkflowRunStatus.RUNNING,
                minutes_ago,
                run_type=WorkflowRunType.REVIEW_ASSISTANT,
                independent_run=True,
            )
        )
        for minutes_ago in (2, 1)
    ]
    await _start_progress(ended_run, "Review", ProgressLevel.NODE, total_steps=2)
    await _start_progress(sibling_run, "Review", ProgressLevel.NODE, total_steps=2)

    await cancel_workflow_progress(
        seeder.project_id, WorkflowRunType.REVIEW_ASSISTANT, ended_run
    )

    [ended] = await _progress_for(ended_run)
    [sibling] = await _progress_for(sibling_run)
    assert ended.completed_at is not None
    assert sibling.completed_at is None


@pytest.mark.asyncio
async def test_project_progress_lists_the_revisions_entries_oldest_first(
    seeder: Seeder,
) -> None:
    first_run = uuid.UUID(await seeder.run(WorkflowRunStatus.COMPLETED, 3))
    second_run = uuid.UUID(
        await seeder.run(
            WorkflowRunStatus.RUNNING, 2, run_type=WorkflowRunType.ADVOCACY_TONE_V2
        )
    )
    other_revision_run = uuid.UUID(
        await seeder.run(WorkflowRunStatus.RUNNING, 1, revision=2)
    )
    async with get_async_db_session() as session:
        # Inserted newest first, so only the ordering puts them in order.
        for run_id, name, minute in (
            (other_revision_run, "Other revision", 3),
            (second_run, "Second", 2),
            (first_run, "First", 1),
        ):
            session.add(
                WorkflowProgress(
                    workflow_run_id=run_id,
                    name=name,
                    level=ProgressLevel.NODE,
                    created_at=datetime(2026, 1, 1, 0, minute, tzinfo=UTC),
                )
            )
        await session.commit()

    entries = await get_project_workflow_progress(seeder.project_id, revision=1)

    assert [entry.name for entry in entries] == ["First", "Second"]
