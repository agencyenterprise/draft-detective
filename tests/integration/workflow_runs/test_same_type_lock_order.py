"""The same-type lock holds a PENDING run back while a run of its type is RUNNING.

A type holds at most one waiting run (the unique index on workflow_runs), so
the queue never orders two PENDING runs any more: a RUNNING run holds back the
PENDING one, and a run that passes claims the queue (it is RUNNING from then
on), so a run that shows up later waits for it. These run on real rows because
the order comes from the query.
"""

import asyncio
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy import func, select

from lib.config.database import get_async_db_session
from lib.models.workflow_run import WorkflowRunStatus
from lib.services.workflow_runs.orchestration import (
    DEPENDENCY_CHECK_INTERVAL,
    wait_for_dependencies,
)
from lib.services.workflow_runs.queue import (
    claim_same_type_queue_head,
    queue_lock_key,
)
from lib.workflows.models import WorkflowCancelledError, WorkflowRunType
from tests.integration.workflow_runs.queue_support import RUN_TYPE, Seeder


class WouldWait(Exception):
    """Raised in place of the poll sleep: the run is held by the lock."""


_real_sleep = asyncio.sleep


async def _poll_sleep_would_wait(delay: float) -> None:
    """asyncio.sleep is one object everywhere, so only the poll's sleep raises."""
    if delay == DEPENDENCY_CHECK_INTERVAL:
        raise WouldWait
    await _real_sleep(delay)


@pytest.fixture(autouse=True)
def lock_only_manifest() -> Iterator[MagicMock]:
    """A manifest with no dependencies, so only the same-type lock can block
    unless a test adds one."""
    manifest = MagicMock()
    manifest.independent_runs = False
    manifest.required_dependencies = []
    manifest.optional_dependencies = []
    with (
        patch(
            "lib.services.workflow_runs.orchestration.get_workflow_manifest",
            return_value=manifest,
        ),
        patch(
            "lib.services.workflow_runs.orchestration.asyncio.sleep",
            side_effect=_poll_sleep_would_wait,
        ),
    ):
        yield manifest


async def _proceeds(seeder: Seeder, run_id: str) -> bool:
    try:
        await wait_for_dependencies(RUN_TYPE, str(seeder.project_id), run_id)
    except WouldWait:
        return False
    return True


@pytest.mark.asyncio
async def test_running_run_holds_back_an_older_pending_one(seeder: Seeder) -> None:
    older = await seeder.run(WorkflowRunStatus.PENDING, minutes_ago=2)
    await seeder.run(WorkflowRunStatus.RUNNING, minutes_ago=1)

    assert not await _proceeds(seeder, older)


@pytest.mark.asyncio
async def test_finished_runs_do_not_hold_back_a_pending_one(
    seeder: Seeder,
) -> None:
    await seeder.run(WorkflowRunStatus.COMPLETED, minutes_ago=4)
    await seeder.run(WorkflowRunStatus.FAILED, minutes_ago=3)
    pending = await seeder.run(WorkflowRunStatus.PENDING, minutes_ago=1)

    assert await _proceeds(seeder, pending)


@pytest.mark.asyncio
async def test_a_run_that_passes_is_running_from_then_on(seeder: Seeder) -> None:
    pending = await seeder.run(WorkflowRunStatus.PENDING, minutes_ago=1)

    assert await _proceeds(seeder, pending)
    assert await seeder.status(pending) == WorkflowRunStatus.RUNNING


@pytest.mark.asyncio
async def test_an_older_run_committed_late_waits_for_one_that_passed(
    seeder: Seeder,
) -> None:
    """Runs take created_at before they commit, so an older run can become
    visible after a newer one already passed."""
    newer = await seeder.run(WorkflowRunStatus.PENDING, minutes_ago=1)
    assert await _proceeds(seeder, newer)

    older = await seeder.run(WorkflowRunStatus.PENDING, minutes_ago=2)

    assert not await _proceeds(seeder, older)


@pytest.mark.asyncio
async def test_runs_of_other_types_and_revisions_do_not_hold_a_run_back(
    seeder: Seeder,
) -> None:
    await seeder.run(
        WorkflowRunStatus.RUNNING,
        minutes_ago=3,
        run_type=WorkflowRunType.DOCUMENT_PROCESSING,
    )
    await seeder.run(WorkflowRunStatus.RUNNING, minutes_ago=2, revision=2)
    pending = await seeder.run(WorkflowRunStatus.PENDING, minutes_ago=1)

    assert await _proceeds(seeder, pending)


@pytest.mark.asyncio
async def test_claiming_a_deleted_run_stops_it(seeder: Seeder) -> None:
    with pytest.raises(WorkflowCancelledError):
        await claim_same_type_queue_head(str(uuid.uuid4()))


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "ended_as", [WorkflowRunStatus.CANCELLED, WorkflowRunStatus.FAILED]
)
async def test_a_run_that_ends_while_blocked_on_the_queue_lock_is_not_admitted(
    seeder: Seeder, ended_as: WorkflowRunStatus
) -> None:
    run = await seeder.run(WorkflowRunStatus.PENDING, minutes_ago=1)
    key = queue_lock_key(seeder.project_id, RUN_TYPE, 1)
    async with get_async_db_session() as holder:
        await holder.execute(select(func.pg_advisory_lock(key)))
        claim = asyncio.create_task(claim_same_type_queue_head(run))
        await asyncio.sleep(0.5)  # the claim has read its position and waits
        await seeder.set(run, status=ended_as)
        await holder.execute(select(func.pg_advisory_unlock(key)))
        await holder.commit()

    with pytest.raises(WorkflowCancelledError):
        await claim
    assert await seeder.status(run) == ended_as


@pytest.mark.asyncio
async def test_a_claim_starts_the_clock_the_reaper_reads(seeder: Seeder) -> None:
    """The reaper times a RUNNING run that never beat from its started_at. A
    claim that left it NULL would keep a run whose process died before the
    first beat RUNNING for good, holding its type's queue."""
    run = await seeder.run(WorkflowRunStatus.PENDING, minutes_ago=1)
    before = datetime.now(UTC)

    assert await _proceeds(seeder, run)

    started_at = (await seeder.get(run)).started_at
    assert started_at is not None
    assert before <= started_at <= datetime.now(UTC)


@pytest.mark.asyncio
async def test_a_run_held_by_a_dependency_waits_without_claiming_the_queue(
    seeder: Seeder, lock_only_manifest: MagicMock
) -> None:
    """While a dependency holds the run back it only reads the queue: claimed,
    it would sit RUNNING with no heartbeat until the reaper failed it."""
    lock_only_manifest.required_dependencies = [WorkflowRunType.DOCUMENT_PROCESSING]
    dependency = await seeder.run(
        WorkflowRunStatus.RUNNING,
        minutes_ago=2,
        run_type=WorkflowRunType.DOCUMENT_PROCESSING,
    )
    run = await seeder.run(WorkflowRunStatus.PENDING, minutes_ago=1)

    assert not await _proceeds(seeder, run)
    assert await seeder.status(run) == WorkflowRunStatus.PENDING

    await seeder.set(dependency, status=WorkflowRunStatus.COMPLETED)

    assert await _proceeds(seeder, run)
    assert await seeder.status(run) == WorkflowRunStatus.RUNNING
