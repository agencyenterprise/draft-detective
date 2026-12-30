"""Use the real run queue and graph, replacing only the mapping model calls."""

import asyncio
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from unittest.mock import patch

import pytest
from deepagents.backends.utils import create_file_data, file_data_to_string
from fastapi import BackgroundTasks, HTTPException
from langgraph.checkpoint.memory import InMemorySaver

from lib.agents.live_report_agent import live_report_reader
from lib.agents.reasoning_map.agent import TaskOutput
from lib.agents.reasoning_map.tool import DECISIONS, MAP_JSON
from lib.api.routers.live_report_maps import map_intake, selected_map
from lib.api.routers.reasoning_maps import (
    MapRequest,
    generate_map,
    read_map,
    read_map_conversation,
)
from lib.api.routers.workflows import get_workflow_raw_state
from lib.config.database import get_async_db_session
from lib.config.env import config
from lib.models.file import File, FileRole
from lib.models.project import Project, ProjectKind
from lib.models.user import User, UserRole
from lib.models.workflow_run import WorkflowRun, WorkflowRunStatus
from lib.services.chat.events import ChatEvent
from lib.services.chat.history import thread_config
from lib.services.live_report_maps import (
    INTAKE,
    ReportMapRequest,
    approve_map,
    report_files,
    report_usage,
)
from lib.services.live_reports import open_conversation
from lib.services.projects.service import create_project
from lib.services.projects.share_links import enable_sharing
from lib.services.reasoning_maps import history, reserve
from lib.services.workflow_runs.service import cancel_workflow_run, create_workflow_run
from lib.workflows.context import ContextSchema
from lib.workflows.models import WorkflowRunType
from lib.workflows.reasoning_map.state import ReasoningMapConfig
from tests.integration.test_live_reports import user as user
from tests.unit.agents.reasoning_map.fake_agent import FakeCoordinator, fake_task, turns
from tests.unit.agents.reasoning_map.map_fixture import REPORT


async def ready_project(owner: User, kind: ProjectKind) -> Project:
    project = await create_project("Housing", owner, kind=kind)
    async with get_async_db_session() as session:
        session.add(
            File(
                project_id=project.id,
                role=FileRole.MAIN,
                revision=1,
                file_name="housing.md",
                file_path="housing.md",
                file_type="text/markdown",
                content_hash="hash",
                file_size=len(REPORT),
                markdown=REPORT,
            )
        )
        await session.commit()
    await create_workflow_run(
        str(project.id),
        WorkflowRunStatus.COMPLETED,
        WorkflowRunType.DOCUMENT_PROCESSING,
        str(uuid.uuid4()),
    )
    return project


@pytest.fixture(autouse=True)
def coordinator(monkeypatch: pytest.MonkeyPatch) -> None:
    agent = FakeCoordinator(messages=turns())
    monkeypatch.setattr(
        "lib.workflows.reasoning_map.orchestrator.build_llm", lambda *_: agent
    )


@pytest.mark.asyncio
async def test_concurrent_starts_join_only_identical_inputs(user: User) -> None:
    project = await ready_project(user, ProjectKind.REVIEW)
    request = ReasoningMapConfig(project_id=str(project.id), source_hash="abc")
    results = await asyncio.gather(
        *(reserve(project, request, False, started_by=user.id) for _ in range(3))
    )
    assert sum(created for _, created in results) == 1
    assert len({run.id for run, _ in results}) == 1
    with pytest.raises(HTTPException, match="different inputs"):
        await reserve(
            project,
            request.model_copy(update={"source_hash": "changed"}),
            False,
            started_by=user.id,
        )


@pytest.mark.asyncio
async def test_project_run_publishes_once_and_survives_regeneration(user: User) -> None:
    project = await ready_project(user, ProjectKind.REVIEW)
    tasks = BackgroundTasks()
    request = MapRequest(revision=1)
    with (
        patch.object(config, "OPENAI_API_KEY", "unused"),
        patch("lib.workflows.reasoning_map.manifest.run_task", fake_task),
    ):
        first = await generate_map(project.id, request, tasks, user)
        await tasks()
        [item] = await history(project.id, 1)
        assert item.ready, item.run.failure_message
        assert item.checked == item.total == 3
        again = await generate_map(project.id, request, BackgroundTasks(), user)
        assert again.reused and again.run_id == first.run_id
        request.regenerate = True
        next_run = await generate_map(project.id, request, BackgroundTasks(), user)
        assert next_run.run_id != first.run_id
        await cancel_workflow_run(str(next_run.run_id), str(project.id))
        with pytest.raises(HTTPException, match="passed all checks"):
            await read_map(project.id, 1, next_run.run_id, user)
        other = await ready_project(user, ProjectKind.REVIEW)
        with pytest.raises(HTTPException, match="Map not found"):
            await read_map(other.id, 1, first.run_id, user)
    detail = await read_map(project.id, 1, first.run_id, user)
    assert detail.result.document_map.facts[0].text.startswith("In the")
    assert detail.result.document_map.facts[0].lines
    raw = await get_workflow_raw_state(str(first.run_id), None, user)
    assert raw.state_json and "messages" not in raw.state_json
    admin = user.model_copy(update={"role": UserRole.ADMIN})
    thread = await read_map_conversation(project.id, 1, first.run_id, admin)
    assert [m["type"] for m in thread.messages] == [
        "human",
        "ai",
        "tool",
        "ai",
        "tool",
        "tool",
        "tool",
        "ai",
        "tool",
        "ai",
    ]
    calls = [c for m in thread.messages for c in m.get("tool_calls", [])]
    assert [c["args"]["target"] for c in calls] == [
        "draft",
        "map",
        "C1",
        "R1",
        "review",
    ]
    assert {m["tool_call_id"] for m in thread.messages if m["type"] == "tool"} == {
        c["id"] for c in calls
    }
    assert detail.result.summary == "The checked map is ready."
    with pytest.raises(HTTPException, match="Map not found"):
        await read_map_conversation(project.id, 2, first.run_id, admin)
    link = (await enable_sharing(project.id, user)).share_link
    assert link
    with pytest.raises(HTTPException, match="Access denied"):
        await get_workflow_raw_state(str(first.run_id), link.token, None)
    with pytest.raises(HTTPException, match="Map not found"):
        await read_map(project.id, 2, first.run_id, user)


@pytest.mark.asyncio
async def test_live_report_pins_checked_map_and_rejects_stale_approval(
    user: User,
) -> None:
    project = await ready_project(user, ProjectKind.LIVE_REPORT)
    thread = await open_conversation(project, user)
    saver = InMemorySaver()

    @asynccontextmanager
    async def checkpoint() -> AsyncIterator[InMemorySaver]:
        yield saver

    async def plan() -> AsyncIterator[ChatEvent]:
        yield {"t": "text", "v": "planning"}

    intake = create_file_data("## In scope\n- Findings\n## Audience\nStates")
    files = {INTAKE: intake, "/attachments/housing.md": create_file_data(REPORT)}
    await live_report_reader(saver).aupdate_state(
        thread_config(str(thread.id)), {"files": files}, as_node="__start__"
    )
    request = ReportMapRequest(
        intake_time=intake["modified_at"], answers={"Audience": "Governors"}
    )
    with (
        patch.object(config, "OPENAI_API_KEY", "unused"),
        patch("lib.services.chat.thread_state.get_checkpointer", checkpoint),
        patch("lib.services.live_report_maps.get_checkpointer", checkpoint),
        patch("lib.workflows.reasoning_map.manifest.run_task", fake_task),
    ):
        tasks = BackgroundTasks()
        chosen = await map_intake(project.id, request, tasks, user)
        assert chosen == await map_intake(project.id, request, BackgroundTasks(), user)
        assert chosen == await selected_map(project.id, user)
        with pytest.raises(HTTPException, match="incomplete"):
            await anext(approve_map(thread, chosen.run_id, plan()))
        await tasks()
        assert (
            len(await report_usage(thread)) == 8
        )  # five helpers and three billed delegations
        assert [e async for e in approve_map(thread, chosen.run_id, plan())] == [
            {"t": "text", "v": "planning"}
        ]
        mounted = await report_files(thread)
        assert "Governors" in file_data_to_string(
            mounted["/live-report/author-answers.json"]
        )
        assert "C1" in file_data_to_string(mounted["/live-report/reasoning-map.md"])
        request.current_id = chosen.run_id
        request.correction = "Keep the audience explicit."
        tasks = BackgroundTasks()
        corrected = await map_intake(project.id, request, tasks, user)
        assert corrected.run_id != chosen.run_id and not corrected.approved
        assert "/live-report/reasoning-map.md" not in await report_files(thread)
        with pytest.raises(HTTPException, match="changed"):
            await anext(approve_map(thread, chosen.run_id, plan()))
        await tasks()
        assert (await history(project.id, 1))[0].ready
        assert len(await report_usage(thread)) == 16

        # With default scope and no answers, the report can adopt a map
        # generated from its project tab without charging the report again.
        tasks = BackgroundTasks()
        default = await generate_map(project.id, MapRequest(revision=1), tasks, user)
        await tasks()
        updated = create_file_data(
            "## In scope\nAll body sections\n## Out of scope\nFront matter, references and appendices"
        )
        await live_report_reader(saver).aupdate_state(
            thread_config(str(thread.id)),
            {"files": {INTAKE: updated}},
            as_node="__start__",
        )
        assert await selected_map(project.id, user) is None
        with pytest.raises(HTTPException, match="intake changed"):
            await map_intake(project.id, request, BackgroundTasks(), user)
        adopted = await map_intake(
            project.id,
            ReportMapRequest(intake_time=updated["modified_at"]),
            BackgroundTasks(),
            user,
        )
        assert adopted.reused and adopted.run_id == default.run_id
        assert len(await report_usage(thread)) == 16


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "stage,expected",
    [
        ("draft", "Drafting the map failed because the model request timed out."),
        ("check", "An independent check failed (RuntimeError)."),
        ("review", "The final review failed because the model request timed out."),
    ],
)
async def test_failed_map_reports_cause_and_cannot_be_reused(
    user: User, stage: str, expected: str
) -> None:
    project = await ready_project(user, ProjectKind.REVIEW)

    async def interrupted(
        context: ContextSchema,
        inputs: dict[str, str],
        outputs: list[str],
        instruction: str,
    ) -> TaskOutput:
        if (stage == "draft" and outputs == [MAP_JSON]) or (
            stage == "review" and DECISIONS in outputs
        ):
            raise TimeoutError("private diagnostic")
        if stage == "check" and "/map-checks/C1.md" in outputs:
            raise RuntimeError("Interrupted checker")
        return await fake_task(context, inputs, outputs, instruction)

    tasks = BackgroundTasks()
    with (
        patch.object(config, "OPENAI_API_KEY", "unused"),
        patch("lib.workflows.reasoning_map.manifest.run_task", interrupted),
    ):
        request = MapRequest(revision=1)
        first = await generate_map(project.id, request, tasks, user)
        await tasks()
        [item] = await history(project.id, 1)
        assert item.run.status == WorkflowRunStatus.FAILED
        assert item.run.failure_message == expected
        async with get_async_db_session() as session:
            run = await session.get(WorkflowRun, first.run_id)
            assert run and run.failure_message == expected
        assert not item.ready
        with pytest.raises(HTTPException, match="passed all checks"):
            await read_map(project.id, 1, first.run_id, user)
        retry = await generate_map(project.id, request, BackgroundTasks(), user)
        assert not retry.reused and retry.run_id != first.run_id
