"""A start creates the waiting run of its type, or joins the one that exists.

Runs against the real database: the unique indexes are what keep a type to
one RUNNING and one waiting run, so mocks could not show it.
"""

import asyncio
import uuid
from collections.abc import AsyncIterator
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio
from fastapi import BackgroundTasks
from sqlalchemy import delete, func, null, select, update
from sqlalchemy.exc import IntegrityError
from sqlmodel import col

from lib.api.services.workflow_runner import start_workflow_run
from lib.config.database import get_async_db_session
from lib.models.project import AccessLevel, Project
from lib.models.user import User, UserRole
from lib.models.workflow_run import (
    WorkflowRun,
    WorkflowRunStatus,
    WorkflowRunType,
)
from lib.services.workflow_runs.gates import (
    approve_gate,
    release_runs_awaiting_approval,
)
from lib.services.workflow_runs.start import (
    RunRequest,
    get_waiting_run,
    start_or_join_run,
)
from lib.workflows.models import WorkflowGate
from lib.workflows.registry import get_config_type

ABBREVIATIONS = WorkflowRunType.ABBREVIATION_SCAN_V2
CLAIM = WorkflowRunType.CLAIM_REFERENCE_VALIDATION_V2
REVIEW_ASSISTANT = WorkflowRunType.REVIEW_ASSISTANT


@pytest_asyncio.fixture
async def project_id() -> AsyncIterator[str]:
    user = User(
        id=uuid.uuid4(),
        email=f"start-or-join-{uuid.uuid4()}@example.com",
        name="start or join",
        role=UserRole.USER,
        show_experimental_features=False,
    )
    project = Project(id=uuid.uuid4(), user_id=user.id, title="start or join")
    for row in (user, project):
        async with get_async_db_session() as session:
            session.add(row)
            await session.commit()

    yield str(project.id)

    async with get_async_db_session() as session:
        # Deleting the project cascades to its runs and gate approvals.
        await session.execute(delete(Project).where(col(Project.id) == project.id))
        await session.execute(delete(User).where(col(User.id) == user.id))
        await session.commit()


async def _owner(project_id: str) -> uuid.UUID:
    async with get_async_db_session() as session:
        owner = await session.scalar(
            select(col(Project.user_id)).where(col(Project.id) == project_id)
        )
    assert owner is not None
    return owner


async def _start(
    project_id: str,
    workflow_type: WorkflowRunType = ABBREVIATIONS,
    *,
    revision: int = 1,
    gated: bool = False,
    model: str | None = None,
):
    """A start by the project's owner."""
    config = get_config_type(workflow_type).model_validate(
        {"project_id": project_id, "model": model}
    )
    request = RunRequest(
        config=config,  # type: ignore[arg-type]  # one of the WorkflowConfig union
        revision=revision,
        started_by=await _owner(project_id),
    )
    return await start_or_join_run(request, gated=gated)


async def _release(project_id: str, revision: int = 1) -> list[WorkflowRun]:
    """The owner approves: every run whose gates are now all met is released."""
    return await release_runs_awaiting_approval(
        project_id, revision, released_by=await _owner(project_id)
    )


async def _row(run_id: str) -> WorkflowRun:
    async with get_async_db_session() as session:
        run = await session.get(WorkflowRun, uuid.UUID(run_id))
    assert run is not None
    return run


async def _set_status(run_id: str, status: WorkflowRunStatus) -> None:
    async with get_async_db_session() as session:
        await session.execute(
            update(WorkflowRun)
            .where(col(WorkflowRun.id) == run_id)
            .values(status=status)
        )
        await session.commit()


async def _statuses(
    project_id: str, workflow_type: WorkflowRunType, revision: int = 1
) -> list[WorkflowRunStatus]:
    async with get_async_db_session() as session:
        stmt = (
            select(col(WorkflowRun.status))
            .where(
                col(WorkflowRun.project_id) == project_id,
                col(WorkflowRun.type) == workflow_type,
                col(WorkflowRun.revision) == revision,
            )
            .order_by(col(WorkflowRun.created_at))
        )
        return list((await session.execute(stmt)).scalars().all())


@pytest.mark.asyncio
async def test_a_start_while_one_runs_queues_one_and_a_third_joins_it(project_id):
    first = await _start(project_id)
    await _set_status(first.run_id, WorkflowRunStatus.RUNNING)

    second = await _start(project_id, model="openai:gpt-6.1-sol")
    third = await _start(project_id, model="openai:gpt-6-luna")

    assert second.created and second.schedule
    assert third.run_id == second.run_id
    assert not third.created and not third.schedule
    # The joined run keeps the model its row records.
    assert third.model == "openai:gpt-6.1-sol"
    assert await _statuses(project_id, ABBREVIATIONS) == [
        WorkflowRunStatus.RUNNING,
        WorkflowRunStatus.PENDING,
    ]


@pytest.mark.asyncio
async def test_concurrent_starts_create_one_run_and_schedule_it_once(project_id):
    starts = await asyncio.gather(*(_start(project_id) for _ in range(8)))

    assert len({start.run_id for start in starts}) == 1
    assert sum(start.schedule for start in starts) == 1
    assert await _statuses(project_id, ABBREVIATIONS) == [WorkflowRunStatus.PENDING]


@pytest.mark.asyncio
async def test_independent_runs_get_a_new_row_each(project_id):
    starts = [await _start(project_id, REVIEW_ASSISTANT) for _ in range(3)]
    await _set_status(starts[0].run_id, WorkflowRunStatus.RUNNING)
    starts.append(await _start(project_id, REVIEW_ASSISTANT))

    assert len({start.run_id for start in starts}) == 4
    assert all(start.created and start.schedule for start in starts)


@pytest.mark.asyncio
async def test_a_cancelled_waiting_run_is_not_joined(project_id):
    cancelled = await _start(project_id)
    await _set_status(cancelled.run_id, WorkflowRunStatus.CANCELLED)

    fresh = await _start(project_id)

    assert fresh.run_id != cancelled.run_id
    assert fresh.created and fresh.schedule


@pytest.mark.asyncio
async def test_the_database_refuses_a_second_waiting_run(project_id):
    await _start(project_id)

    with pytest.raises(IntegrityError):
        async with get_async_db_session() as session:
            session.add(
                WorkflowRun(
                    project_id=uuid.UUID(project_id),
                    type=ABBREVIATIONS,
                    status=WorkflowRunStatus.AWAITING_APPROVAL,
                    langgraph_thread_id=str(uuid.uuid4()),
                    revision=1,
                )
            )
            await session.commit()


@pytest.mark.asyncio
async def test_a_gated_start_parks_and_later_starts_join_the_parked_run(project_id):
    parked = await _start(project_id, CLAIM, gated=True, model="openai:gpt-6.1-sol")
    again = await _start(project_id, CLAIM, gated=True)

    assert parked.status == WorkflowRunStatus.AWAITING_APPROVAL
    assert not parked.schedule
    assert again.run_id == parked.run_id and not again.schedule

    # The gate was approved but nothing released the run: an ungated start
    # releases it and schedules it, on the model its row records.
    await approve_gate(project_id, 1, WorkflowGate.REFERENCE_REVIEW)
    released = await _start(project_id, CLAIM, model="openai:gpt-6-luna")
    after = await _start(project_id, CLAIM)

    assert released.run_id == parked.run_id
    assert released.status == WorkflowRunStatus.PENDING and released.schedule
    assert released.model == "openai:gpt-6.1-sol"
    assert after.run_id == parked.run_id and not after.schedule


@pytest.mark.asyncio
@pytest.mark.parametrize("revision", range(1, 7))
async def test_a_start_racing_a_gate_approval_schedules_the_run_once(
    project_id, revision
):
    """Starts that read the gate as unapproved (gated) and as approved race the
    approval and its release: one waiting run, scheduled exactly once."""

    async def approve_and_release():
        await approve_gate(project_id, revision, WorkflowGate.REFERENCE_REVIEW)
        return await _release(project_id, revision)

    results = await asyncio.gather(
        _start(project_id, CLAIM, revision=revision, gated=True),
        approve_and_release(),
        _start(project_id, CLAIM, revision=revision, gated=True),
        _start(project_id, CLAIM, revision=revision),
    )
    starts = [results[0], results[2], results[3]]
    released = results[1]

    assert await _statuses(project_id, CLAIM, revision) == [WorkflowRunStatus.PENDING]
    assert len({start.run_id for start in starts}) == 1
    assert sum(start.schedule for start in starts) + len(released) == 1


@pytest.mark.asyncio
async def test_one_running_run_per_type(project_id):
    first = await _start(project_id)
    await _set_status(first.run_id, WorkflowRunStatus.RUNNING)
    second = await _start(project_id)

    with pytest.raises(IntegrityError):
        await _set_status(second.run_id, WorkflowRunStatus.RUNNING)

    async with get_async_db_session() as session:
        running = await session.scalar(
            select(func.count()).where(
                col(WorkflowRun.project_id) == project_id,
                col(WorkflowRun.status) == WorkflowRunStatus.RUNNING,
            )
        )
    assert running == 1


@pytest.mark.asyncio
async def test_start_workflow_run_queues_one_behind_a_running_run(project_id):
    """Through the API's start path: the second start queues a run, which records
    its config and starter, and schedules it; the third joins it and schedules
    nothing."""
    project = MagicMock(id=uuid.UUID(project_id), current_revision=1)
    config = get_config_type(ABBREVIATIONS)(project_id=project_id)
    background_tasks = BackgroundTasks()
    with (
        patch(
            "lib.api.services.workflow_runner.get_project_access",
            new=AsyncMock(return_value=(project, AccessLevel.WRITE)),
        ),
        patch(
            "lib.api.services.workflow_runner.assert_project_has_main_file",
            new=AsyncMock(),
        ),
        patch("lib.api.services.workflow_runner._assert_api_key_available"),
    ):
        user = MagicMock(id=await _owner(project_id))
        first = await start_workflow_run(config, user, background_tasks)
        await _set_status(first, WorkflowRunStatus.RUNNING)
        second = await start_workflow_run(config, user, background_tasks)
        third = await start_workflow_run(config, user, background_tasks)

    assert third == second != first
    assert [task.kwargs["workflow_run_id"] for task in background_tasks.tasks] == [
        first,
        second,
    ]
    queued = await _row(second)
    assert queued.started_by_user_id == user.id
    assert queued.config_json == config.model_dump(mode="json")
    assert await _statuses(project_id, ABBREVIATIONS) == [
        WorkflowRunStatus.RUNNING,
        WorkflowRunStatus.PENDING,
    ]


@pytest.mark.asyncio
async def test_a_start_that_sees_the_waiting_run_start_queues_a_new_one(
    project_id: str,
) -> None:
    """The waiting run claims the queue between this start's insert, which it
    blocked, and the start's read of the slot: the start tries again and
    queues a run behind it instead of returning nothing."""
    waiting = await _start(project_id)

    async def started_meanwhile(*args: Any) -> WorkflowRun | None:
        await _set_status(waiting.run_id, WorkflowRunStatus.RUNNING)
        return await get_waiting_run(*args)

    with patch(
        "lib.services.workflow_runs.start.get_waiting_run",
        new=AsyncMock(side_effect=started_meanwhile),
    ):
        start = await _start(project_id)

    assert start.run_id != waiting.run_id
    assert start.created and start.schedule
    assert await _statuses(project_id, ABBREVIATIONS) == [
        WorkflowRunStatus.RUNNING,
        WorkflowRunStatus.PENDING,
    ]


@pytest.mark.asyncio
async def test_a_start_that_never_settles_gives_up(project_id: str) -> None:
    """A slot that stays taken while no waiting run can be read fails the start
    instead of looping."""
    await _start(project_id)

    with (
        patch(
            "lib.services.workflow_runs.start.get_waiting_run",
            new=AsyncMock(return_value=None),
        ),
        pytest.raises(RuntimeError),
    ):
        async with asyncio.timeout(10):  # a start that never gives up fails here
            await _start(project_id)

    assert await _statuses(project_id, ABBREVIATIONS) == [WorkflowRunStatus.PENDING]


def _released_meanwhile(run_id: str, status: WorkflowRunStatus) -> Any:
    """A claim that loses because another request released the run first and
    its runner moved it on to ``status``."""

    async def lose_claim(claimed_id: str, released_by: uuid.UUID) -> bool:
        assert claimed_id == run_id
        await _set_status(run_id, status)
        return False

    return patch(
        "lib.services.workflow_runs.start.claim_run_awaiting_approval",
        new=AsyncMock(side_effect=lose_claim),
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "moved_to",
    [
        WorkflowRunStatus.PENDING,
        WorkflowRunStatus.RUNNING,
        WorkflowRunStatus.COMPLETED,
        WorkflowRunStatus.FAILED,
    ],
)
async def test_a_lost_release_joins_the_run_someone_else_released(project_id, moved_to):
    parked = await _start(project_id, CLAIM, gated=True)
    await approve_gate(project_id, 1, WorkflowGate.REFERENCE_REVIEW)

    with _released_meanwhile(parked.run_id, moved_to):
        start = await _start(project_id, CLAIM)

    assert start.run_id == parked.run_id
    assert start.status == moved_to
    assert not start.schedule and not start.created
    assert await _statuses(project_id, CLAIM) == [moved_to]


@pytest.mark.asyncio
async def test_a_lost_release_of_a_cancelled_run_starts_a_new_one(project_id):
    parked = await _start(project_id, CLAIM, gated=True)
    await approve_gate(project_id, 1, WorkflowGate.REFERENCE_REVIEW)

    with _released_meanwhile(parked.run_id, WorkflowRunStatus.CANCELLED):
        start = await _start(project_id, CLAIM)

    assert start.run_id != parked.run_id
    assert start.created and start.schedule
    assert await _statuses(project_id, CLAIM) == [
        WorkflowRunStatus.CANCELLED,
        WorkflowRunStatus.PENDING,
    ]


@pytest.mark.asyncio
async def test_a_parked_run_released_by_an_approval_right_after_insert(project_id):
    """The approval lands between this start's insert and its gate re-check,
    and releases the run first: the start reports it PENDING, not gated, and
    leaves scheduling to the approval."""
    released: list[WorkflowRun] = []

    async def approve_meanwhile(*args: object) -> list[WorkflowGate]:
        await approve_gate(project_id, 1, WorkflowGate.REFERENCE_REVIEW)
        released.extend(await _release(project_id))
        return []

    with patch(
        "lib.services.workflow_runs.start.get_unsatisfied_gates",
        new=AsyncMock(side_effect=approve_meanwhile),
    ):
        start = await _start(project_id, CLAIM, gated=True)

    assert [str(run.id) for run in released] == [start.run_id]
    assert start.status == WorkflowRunStatus.PENDING
    assert start.created and not start.schedule


@pytest.mark.asyncio
async def test_a_new_run_carries_its_config_and_starter_and_a_join_keeps_them(
    project_id,
):
    first = await _start(project_id, model="openai:gpt-6.1-sol")
    joined = await _start(project_id, model="openai:gpt-6-luna")

    run = await _row(first.run_id)
    assert joined.run_id == first.run_id
    assert run.started_by_user_id == await _owner(project_id)
    assert run.config_json is not None
    assert run.config_json["model"] == "openai:gpt-6.1-sol"
    assert run.config_json["type"] == ABBREVIATIONS.value
    assert "openai_api_key" not in run.config_json


@pytest.mark.asyncio
async def test_a_released_run_keeps_its_config_and_runs_for_whoever_released_it(
    project_id,
):
    parked = await _start(project_id, CLAIM, gated=True, model="openai:gpt-6.1-sol")
    approver = User(
        id=uuid.uuid4(),
        email=f"approver-{uuid.uuid4()}@example.com",
        name="approver",
        role=UserRole.USER,
        show_experimental_features=False,
    )
    async with get_async_db_session() as session:
        session.add(approver)
        await session.commit()
    try:
        await approve_gate(project_id, 1, WorkflowGate.REFERENCE_REVIEW)
        [released] = await release_runs_awaiting_approval(
            project_id, 1, released_by=approver.id
        )
        run = await _row(parked.run_id)
    finally:
        async with get_async_db_session() as session:
            await session.execute(delete(User).where(col(User.id) == approver.id))
            await session.commit()

    assert run.status == WorkflowRunStatus.PENDING
    assert run.started_by_user_id == released.started_by_user_id == approver.id
    assert run.config_json is not None
    assert run.config_json["model"] == "openai:gpt-6.1-sol"


@pytest.mark.asyncio
async def test_an_initial_state_is_stored_on_the_new_run(project_id):
    config = get_config_type(REVIEW_ASSISTANT).model_validate(
        {"project_id": project_id, "outputs": ["reviewer_response_memos"]}
    )
    state = {"type": REVIEW_ASSISTANT.value, "config": config.model_dump(mode="json")}
    start = await start_or_join_run(
        RunRequest(
            config=config,  # type: ignore[arg-type]  # one of the WorkflowConfig union
            revision=1,
            started_by=await _owner(project_id),
            initial_state=state,
        ),
        gated=False,
    )

    async with get_async_db_session() as session:
        stored = await session.scalar(
            select(col(WorkflowRun.state_json)).where(
                col(WorkflowRun.id) == uuid.UUID(start.run_id)
            )
        )
    assert stored == state


async def _is_sql_null(run_id: uuid.UUID, column: Any) -> bool:
    async with get_async_db_session() as session:
        found = await session.scalar(
            select(col(WorkflowRun.id)).where(
                col(WorkflowRun.id) == run_id, column.is_(null())
            )
        )
    return found is not None


@pytest.mark.asyncio
async def test_a_start_without_an_initial_state_leaves_it_sql_null(project_id):
    start = await _start(project_id)

    assert await _is_sql_null(uuid.UUID(start.run_id), col(WorkflowRun.state_json))


@pytest.mark.asyncio
async def test_a_run_created_without_a_config_stores_sql_null(project_id):
    """Not JSON null, which IS NULL would miss."""
    run = WorkflowRun(
        id=uuid.uuid4(),
        project_id=uuid.UUID(project_id),
        type=ABBREVIATIONS,
        langgraph_thread_id=str(uuid.uuid4()),
        status=WorkflowRunStatus.COMPLETED,
        revision=1,
        config_json=None,
    )
    run_id = run.id
    async with get_async_db_session() as session:
        session.add(run)
        await session.commit()

    assert await _is_sql_null(run_id, col(WorkflowRun.config_json))
