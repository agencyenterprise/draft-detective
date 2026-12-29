"""A report's conversation, intake and map must use the same source."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from unittest.mock import patch

import pytest
import pytest_asyncio
from deepagents.backends.utils import create_file_data
from fastapi import BackgroundTasks, HTTPException
from langgraph.checkpoint.memory import InMemorySaver

from lib.agents.live_report_agent import live_report_reader
from lib.agents.reasoning_map.agent import TaskOutput
from lib.agents.reasoning_map.tool import MAP_JSON
from lib.api.routers.live_report_maps import map_intake
from lib.config.database import get_async_db_session
from lib.config.env import config
from lib.models.chat_thread import ChatThread
from lib.models.project import ProjectKind
from lib.models.user import User
from lib.services.chat.events import ChatEvent
from lib.services.chat.history import thread_config
from lib.services.live_report_maps import (
    INTAKE,
    PLAN,
    ReportMapRequest,
    approve_map,
    report_files,
)
from lib.services.live_reports import latest_conversation, open_conversation
from lib.services.projects.service import create_new_revision, get_user_projects
from lib.services.reasoning_maps import history, load_conversation, load_map, reserve
from lib.workflows.context import ContextSchema
from lib.workflows.models import WorkflowRunType
from lib.workflows.reasoning_map.state import ReasoningMapConfig
from tests.integration.test_live_reports import user as user
from tests.integration.test_reasoning_maps import (
    coordinator as coordinator,
)
from tests.integration.test_reasoning_maps import (
    ready_project,
)
from tests.unit.agents.reasoning_map.fake_agent import (
    FakeCoordinator,
    delegate,
    fake_task,
)
from tests.unit.agents.reasoning_map.map_fixture import REPORT

SOURCE = "/attachments/housing.md"


@pytest_asyncio.fixture
async def saver() -> AsyncIterator[InMemorySaver]:
    memory = InMemorySaver()

    @asynccontextmanager
    async def checkpoint() -> AsyncIterator[InMemorySaver]:
        yield memory

    with (
        patch("lib.services.chat.thread_state.get_checkpointer", checkpoint),
        patch("lib.services.live_report_maps.get_checkpointer", checkpoint),
        patch.object(config, "OPENAI_API_KEY", "unused"),
        patch("lib.workflows.reasoning_map.manifest.run_task", fake_task),
    ):
        yield memory


async def mount(
    saver: InMemorySaver, thread: ChatThread, files: dict[str, str]
) -> None:
    await live_report_reader(saver).aupdate_state(
        thread_config(str(thread.id)),
        {"files": {path: create_file_data(text) for path, text in files.items()}},
        as_node="__start__",
    )


async def intake(saver: InMemorySaver, thread: ChatThread) -> ReportMapRequest:
    await mount(saver, thread, {SOURCE: REPORT, INTAKE: "## In scope\nHousing"})
    return ReportMapRequest(
        intake_time=(await report_files(thread))[INTAKE]["modified_at"]
    )


@pytest.mark.asyncio
async def test_revision_requires_new_conversation_and_intake(
    user: User, saver: InMemorySaver
) -> None:
    project = await ready_project(user, ProjectKind.LIVE_REPORT)
    original = await open_conversation(project, user)
    request = await intake(saver, original)
    await create_new_revision(str(project.id), user)
    assert await latest_conversation(project.id) is None
    with pytest.raises(HTTPException, match="intake changed"):
        await map_intake(project.id, request, BackgroundTasks(), user)
    fresh = await latest_conversation(project.id)
    assert fresh and fresh.id != original.id and not await report_files(fresh)
    assert INTAKE in await report_files(original)
    async with get_async_db_session() as session:
        saved = await session.get(ChatThread, original.id)
        assert saved and saved.is_archived


@pytest.mark.asyncio
async def test_wrong_attachment_blocks_mapping_and_approval(
    user: User, saver: InMemorySaver
) -> None:
    async def plan() -> AsyncIterator[ChatEvent]:
        yield {"t": "text", "v": "planning"}

    project = await ready_project(user, ProjectKind.LIVE_REPORT)
    thread = await open_conversation(project, user)
    request = await intake(saver, thread)
    tasks = BackgroundTasks()
    await mount(saver, thread, {SOURCE: "Older report"})
    with pytest.raises(HTTPException, match="document changed"):
        await map_intake(project.id, request, tasks, user)
    assert not await history(project.id, 1)
    await mount(saver, thread, {SOURCE: REPORT})
    chosen = await map_intake(project.id, request, tasks, user)
    await tasks()
    await mount(saver, thread, {SOURCE: "Replaced after mapping"})
    with pytest.raises(HTTPException, match="outdated"):
        await anext(approve_map(thread, chosen.run_id, plan()))


@pytest.mark.asyncio
async def test_unbound_report_cannot_clear_old_work(
    user: User, saver: InMemorySaver
) -> None:
    project = await ready_project(user, ProjectKind.LIVE_REPORT)
    thread = await open_conversation(project, user)
    request = await intake(saver, thread)
    await mount(saver, thread, {PLAN: "Original plan"})
    with pytest.raises(HTTPException, match="older report"):
        await map_intake(project.id, request, BackgroundTasks(), user)
    assert PLAN in await report_files(thread)
    assert not await history(project.id, 1)


@pytest.mark.asyncio
async def test_map_history_does_not_change_project_list(user: User) -> None:
    project = await ready_project(user, ProjectKind.REVIEW)
    await reserve(
        project,
        ReasoningMapConfig(project_id=str(project.id)),
        False,
        started_by=user.id,
    )
    [row] = (await get_user_projects(user)).items
    assert [r.type for r in row.workflow_runs] == [WorkflowRunType.DOCUMENT_PROCESSING]
    assert len(await history(project.id, 1)) == 1


@pytest.mark.asyncio
async def test_unchanged_correction_saves_replies_and_retries_original_request(
    user: User, saver: InMemorySaver
) -> None:
    project = await ready_project(user, ProjectKind.LIVE_REPORT)
    thread = await open_conversation(project, user)
    request = await intake(saver, thread)
    tasks = BackgroundTasks()
    original = await map_intake(project.id, request, tasks, user)
    await tasks()
    request.current_id = original.run_id
    request.correction = "Correct the audience."
    tasks = BackgroundTasks()
    correction = await map_intake(project.id, request, tasks, user)
    assert await map_intake(project.id, request, BackgroundTasks(), user) == correction

    async def unchanged(
        context: ContextSchema,
        inputs: dict[str, str],
        outputs: list[str],
        instruction: str,
    ) -> TaskOutput:
        output = await fake_task(context, inputs, outputs, instruction)
        output.files[MAP_JSON] = inputs[MAP_JSON]
        return output

    agent = FakeCoordinator(messages=iter([delegate("draft"), delegate("draft")]))
    with (
        patch("lib.workflows.reasoning_map.orchestrator.build_llm", return_value=agent),
        patch("lib.workflows.reasoning_map.manifest.run_task", unchanged),
    ):
        await tasks()
    run, state = await load_map(project.id, 1, correction.run_id)
    assert "did not write a correction" in (run.failure_message or "")
    assert len(state.usage) == 4
    conversation = await load_conversation(project.id, 1, correction.run_id)
    assert len([m for m in conversation.messages if m.get("status") == "error"]) == 2
    request.current_id = correction.run_id
    request.correction = ""
    retry = await map_intake(project.id, request, BackgroundTasks(), user)
    assert retry.run_id != correction.run_id
    _, retried = await load_map(project.id, 1, retry.run_id)
    assert retried.config.parent_id == str(original.run_id)
    assert retried.config.correction == "Correct the audience."
