"""The project stores a single coordinator thread, including recovery attempts."""

import asyncio
from unittest.mock import patch

import pytest
from fastapi import BackgroundTasks
from langchain_core.messages import AIMessage

from lib.agents.reasoning_map.agent import TaskOutput
from lib.api.routers.reasoning_maps import MapRequest, generate_map, read_map
from lib.api.services.reasoning_maps import request_map
from lib.config.env import config
from lib.models.project import ProjectKind
from lib.models.user import User
from lib.models.workflow_run import WorkflowRunStatus
from lib.services.live_report_maps import report_usage
from lib.services.live_reports import open_conversation
from lib.services.reasoning_maps import history, load_conversation, load_map
from lib.services.workflow_runs.service import cancel_workflow_run
from lib.workflows.context import ContextSchema
from lib.workflows.reasoning_map.state import MapContext
from tests.integration.test_live_reports import user as user
from tests.integration.test_reasoning_maps import ready_project
from tests.unit.agents.reasoning_map.fake_agent import (
    FakeCoordinator,
    delegate,
    fake_task,
)


@pytest.mark.asyncio
async def test_coordinator_sends_back_only_the_incomplete_check(user: User) -> None:
    project = await ready_project(user, ProjectKind.REVIEW)
    assignments: list[str] = []

    async def helper(
        context: ContextSchema,
        inputs: dict[str, str],
        outputs: list[str],
        instruction: str,
    ) -> TaskOutput:
        assert "Please handle" in instruction
        assignments.append(outputs[0])
        output = await fake_task(context, inputs, outputs, instruction)
        if outputs == ["/map-checks/C1.md"] and assignments.count(outputs[0]) == 1:
            output.files[outputs[0]] = "C1: 1 finding"
        return output

    agent = FakeCoordinator(
        messages=iter(
            [
                delegate("draft"),
                delegate("C1", "map", "R1"),
                delegate("C1"),
                delegate("review"),
                AIMessage(content="All checks passed."),
            ]
        )
    )
    tasks = BackgroundTasks()
    with (
        patch.object(config, "OPENAI_API_KEY", "unused"),
        patch("lib.workflows.reasoning_map.orchestrator.build_llm", return_value=agent),
        patch("lib.workflows.reasoning_map.manifest.run_task", helper),
    ):
        start = await generate_map(project.id, MapRequest(revision=1), tasks, user)
        await tasks()
    [item] = await history(project.id, 1)
    assert item.ready, item.run.failure_message
    assert assignments.count("/map-checks/C1.md") == 2
    assert len(assignments) == 6
    thread = await load_conversation(project.id, 1, start.run_id)
    [rejected] = [m for m in thread.messages if m.get("status") == "error"]
    assert "Missing numbered findings for C1" in rejected["content"]
    assert thread.messages[-1]["content"][0]["text"] == "All checks passed."


@pytest.mark.asyncio
async def test_coordinator_cannot_skip_the_checks(user: User) -> None:
    project = await ready_project(user, ProjectKind.REVIEW)
    agent = FakeCoordinator(messages=iter([delegate("draft"), delegate("review")]))
    tasks = BackgroundTasks()
    with (
        patch.object(config, "OPENAI_API_KEY", "unused"),
        patch("lib.workflows.reasoning_map.orchestrator.build_llm", return_value=agent),
        patch("lib.workflows.reasoning_map.manifest.run_task", fake_task),
    ):
        await generate_map(project.id, MapRequest(revision=1), tasks, user)
        await tasks()
    [item] = await history(project.id, 1)
    assert item.run.status == WorkflowRunStatus.FAILED
    assert not item.ready and item.checked == 0
    assert "invalid or duplicate" in (item.run.failure_message or "")


@pytest.mark.asyncio
async def test_summary_timeout_keeps_the_checked_map(user: User) -> None:
    project = await ready_project(user, ProjectKind.REVIEW)
    agent = FakeCoordinator(
        messages=iter(
            [
                delegate("draft"),
                delegate("map", "C1", "R1"),
                delegate("review"),
            ]
        )
    )
    tasks = BackgroundTasks()
    with (
        patch.object(config, "OPENAI_API_KEY", "unused"),
        patch(
            "lib.workflows.reasoning_map.orchestrator.build_llm",
            side_effect=[agent, agent, agent, TimeoutError("closing summary")],
        ),
        patch("lib.workflows.reasoning_map.manifest.run_task", fake_task),
    ):
        start = await generate_map(project.id, MapRequest(revision=1), tasks, user)
        await tasks()
        again = await generate_map(
            project.id, MapRequest(revision=1), BackgroundTasks(), user
        )
    assert again.reused and again.run_id == start.run_id
    assert (
        await read_map(project.id, 1, start.run_id, user)
    ).result.summary == "Checked"


@pytest.mark.asyncio
async def test_repeated_invalid_output_saves_both_replies_and_usage(user: User) -> None:
    project = await ready_project(user, ProjectKind.REVIEW)
    agent = FakeCoordinator(messages=iter([delegate("draft"), delegate("draft")]))

    async def invalid(
        context: ContextSchema,
        inputs: dict[str, str],
        outputs: list[str],
        instruction: str,
    ) -> TaskOutput:
        result = await fake_task(context, inputs, outputs, instruction)
        result.files.clear()
        return result

    tasks = BackgroundTasks()
    with (
        patch.object(config, "OPENAI_API_KEY", "unused"),
        patch("lib.workflows.reasoning_map.orchestrator.build_llm", return_value=agent),
        patch("lib.workflows.reasoning_map.manifest.run_task", invalid),
    ):
        start = await generate_map(project.id, MapRequest(revision=1), tasks, user)
        await tasks()
    run, state = await load_map(project.id, 1, start.run_id)
    assert run.status == WorkflowRunStatus.FAILED
    assert "did not produce" in (run.failure_message or "")
    assert len(state.usage) == 4
    thread = await load_conversation(project.id, 1, start.run_id)
    calls = [call["id"] for m in thread.messages for call in m.get("tool_calls", [])]
    replies = [m["tool_call_id"] for m in thread.messages if m.get("status") == "error"]
    assert len(calls) == 2 and calls == replies


@pytest.mark.asyncio
@pytest.mark.parametrize("cancel", [True, False])
async def test_partial_helper_usage_survives_interruption(
    user: User, cancel: bool
) -> None:
    project = await ready_project(user, ProjectKind.LIVE_REPORT)
    thread = await open_conversation(project, user)
    agent = FakeCoordinator(messages=iter([delegate("draft")]))

    async def interrupted(
        context: ContextSchema,
        inputs: dict[str, str],
        outputs: list[str],
        instruction: str,
    ) -> TaskOutput:
        await fake_task(context, inputs, outputs, instruction)
        await fake_task(context, inputs, outputs, instruction)
        if cancel:
            assert context.workflow_run_id
            await cancel_workflow_run(context.workflow_run_id, context.project_id)
            await asyncio.sleep(5)  # supervisor should interrupt this
        raise TimeoutError("a later call timed out")

    tasks = BackgroundTasks()
    with (
        patch.object(config, "OPENAI_API_KEY", "unused"),
        patch("lib.workflows.decorators.CANCELLATION_CHECK_INTERVAL", 0.05),
        patch("lib.workflows.reasoning_map.orchestrator.build_llm", return_value=agent),
        patch("lib.workflows.reasoning_map.manifest.run_task", interrupted),
    ):
        start = await request_map(
            project, user, tasks, context=MapContext(), thread_id=thread.id
        )
        await tasks()
    run, state = await load_map(project.id, 1, start.run_id)
    assert run.status == (
        WorkflowRunStatus.CANCELLED if cancel else WorkflowRunStatus.FAILED
    )
    assert len(state.usage) == 3
    assert [r.input_tokens for r in await report_usage(thread)] == [5, 10, 10]
