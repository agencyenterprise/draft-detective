"""A runner cancelled while its setup heartbeat unwinds stays cancelled.

heartbeat_while_preparing cancels its beat on the way out and waits for it.
A cancel aimed at the runner during that wait must reach the runner, or the
runner goes on into its graph and keeps making paid model calls.
"""

import asyncio
from unittest.mock import patch

import pytest

from lib.services.workflow_runs import queue as queue_module
from lib.services.workflow_runs.queue import heartbeat_while_preparing


@pytest.mark.asyncio
async def test_a_runner_cancelled_while_its_setup_beat_unwinds_stays_cancelled(
    stale_run: tuple[str, str],
) -> None:
    run, _ = stale_run
    writing = asyncio.Event()
    unwinding = asyncio.Event()
    steps: list[str] = []

    async def write_that_takes_a_moment_to_unwind(_: str) -> None:
        writing.set()
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            unwinding.set()
            await asyncio.sleep(0.2)
            raise

    async def prepare_then_run_graph() -> None:
        async with heartbeat_while_preparing(run):
            await writing.wait()
        steps.append("graph started")

    with patch.object(
        queue_module,
        "update_workflow_run_heartbeat",
        write_that_takes_a_moment_to_unwind,
    ):
        runner = asyncio.create_task(prepare_then_run_graph())
        await unwinding.wait()
        runner.cancel()

        with pytest.raises(asyncio.CancelledError):
            await runner

    assert steps == []
