"""The project stores a single coordinator thread, including recovery attempts."""

from unittest.mock import patch

import pytest
from fastapi import BackgroundTasks
from langchain_core.messages import AIMessage

from lib.agents.reasoning_map.agent import TaskOutput
from lib.api.routers.reasoning_maps import MapRequest, generate_map
from lib.config.env import config
from lib.models.project import ProjectKind
from lib.models.user import User
from lib.models.workflow_run import WorkflowRunStatus
from lib.services.reasoning_maps import history, load_conversation
from lib.workflows.context import ContextSchema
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
