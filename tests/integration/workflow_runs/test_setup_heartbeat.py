"""A claimed run beats while the runner prepares its state.

The claim makes a run RUNNING before its first graph node writes a heartbeat,
so `heartbeat_while_preparing` keeps the reaper off it during setup, stops
beating when setup ends, and stops the run if it ended meanwhile. These run on
real rows because the reaper's query decides what looks dead.
"""

import asyncio
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest

from lib.models.workflow_run import WorkflowRunStatus
from lib.services.workflow_runs import queue as queue_module
from lib.services.workflow_runs.queue import (
    claim_same_type_queue_head,
    heartbeat_while_preparing,
)
from lib.services.workflow_runs.reaper import _find_stuck_runs
from lib.workflows.models import WorkflowCancelledError
from tests.integration.workflow_runs.queue_support import Seeder

BEAT = 0.05


class SetupFailed(Exception):
    """What the runner's setup raises in these tests."""


@pytest.fixture(autouse=True)
def fast_setup_heartbeat() -> Iterator[None]:
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(queue_module, "SETUP_HEARTBEAT_INTERVAL", BEAT)
        yield


async def _claimed(seeder: Seeder) -> str:
    run = await seeder.run(WorkflowRunStatus.PENDING, minutes_ago=1)
    assert await claim_same_type_queue_head(run) is None
    return run


async def _first_beat(seeder: Seeder, run: str) -> None:
    """Wait for the setup's first heartbeat, however slow the runner is."""
    async with asyncio.timeout(5):
        while (await seeder.get(run)).heartbeat_at is None:
            await asyncio.sleep(BEAT)


@pytest.mark.asyncio
async def test_a_claimed_run_preparing_slowly_is_not_reaped(seeder: Seeder) -> None:
    run = await _claimed(seeder)
    # A setup that has run for over a minute since the claim.
    await seeder.set(run, started_at=datetime.now(UTC) - timedelta(seconds=61))

    async with heartbeat_while_preparing(run):
        await _first_beat(seeder, run)
        stuck = await _find_stuck_runs(60, 7200)

    assert uuid.UUID(run) not in {r.id for r in stuck}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "end", [WorkflowRunStatus.CANCELLED, WorkflowRunStatus.FAILED, "deleted"]
)
async def test_a_run_that_ends_during_setup_stops_before_its_graph(
    seeder: Seeder, end: WorkflowRunStatus | str
) -> None:
    """Cancelled by the user, failed by the reaper or deleted with its project."""
    run = await _claimed(seeder)

    with pytest.raises(WorkflowCancelledError):
        async with heartbeat_while_preparing(run):
            if end == "deleted":
                await seeder.delete(run)
            else:
                await seeder.set(run, status=end)


@pytest.mark.asyncio
async def test_a_failed_setup_stops_beating_and_keeps_its_error(
    seeder: Seeder,
) -> None:
    """The runner records the setup's own error, and graph nodes beat from
    here on: a beat left running would loop for the life of the process."""
    run = await _claimed(seeder)

    loop = asyncio.get_running_loop()
    # A beat that is never cancelled holds the exit until the timeout cancels
    # it. The bound starts once the first beat lands, so it times the exit only.
    async with asyncio.timeout(None) as exit_bound:
        with pytest.raises(SetupFailed):
            async with heartbeat_while_preparing(run):
                await _first_beat(seeder, run)
                failed_at = loop.time()
                exit_bound.reschedule(failed_at + 2)
                raise SetupFailed
    assert loop.time() - failed_at < 1

    await asyncio.sleep(BEAT)  # let a write cut off by the cancel settle
    last_beat = (await seeder.get(run)).heartbeat_at
    await asyncio.sleep(4 * BEAT)

    assert (await seeder.get(run)).heartbeat_at == last_beat
