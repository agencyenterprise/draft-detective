"""A Live Report selects one project workflow version for a particular intake.

Only the server can write the binding. The agent sees a read-only projection
of the approved result, so regenerating from the project never changes a plan.
"""

import json
import re
import uuid
from collections.abc import AsyncIterator, Mapping
from typing import Any

from deepagents.backends.utils import create_file_data, file_data_to_string
from fastapi import HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlmodel import col

from lib.agents.checkpointer import get_checkpointer
from lib.agents.live_report_agent import LIVE_REPORT_DIR, live_report_reader
from lib.config.database import get_async_db_session
from lib.models.chat_thread import ChatThread
from lib.models.project import Project
from lib.models.workflow_run import WorkflowRun, WorkflowRunStatus
from lib.services.chat.events import ChatEvent
from lib.services.chat.history import attachment_path, thread_config
from lib.services.chat.thread_state import load_thread_values
from lib.services.files.service import find_main_file
from lib.services.projects.service import get_project_by_id
from lib.services.reasoning_maps import load_map, source_hash
from lib.services.workflow_runs.cost.breakdown import UsageRecord
from lib.services.workflow_runs.cost.extractor import walk_state_for_usage
from lib.workflows.models import WorkflowRunType
from lib.workflows.reasoning_map.state import MapContext, digest

BINDING = "/report-map.json"
INTAKE = f"{LIVE_REPORT_DIR}/intake.md"
PLAN = f"{LIVE_REPORT_DIR}/research-plan.md"
APPROVE = "The reasoning map is approved. Write the research plan."


class ReportMapRequest(BaseModel):
    intake_time: str
    answers: dict[str, str] = Field(default_factory=dict)
    current_id: uuid.UUID | None = None
    correction: str = Field(default="", max_length=10000)


class ReportMap(BaseModel):
    intake_time: str
    revision: int
    run_id: uuid.UUID
    approved: bool = False
    reused: bool = False


def intake_context(text: str, answers: dict[str, str]) -> MapContext:
    sections = {}
    for name, body in re.findall(r"^## ([^\n]+)\n([\s\S]*?)(?=^## |\Z)", text, re.M):
        name = name.strip()
        if name in sections and name in {"In scope", "Out of scope", "Audience"}:
            raise HTTPException(
                409, f"Clarify the duplicate ‘{name}’ sections before mapping."
            )
        sections[name] = body

    def field(name: str) -> str:
        return " ".join(sections.get(name, "").split())

    if not field("In scope"):
        raise HTTPException(
            409, "Ask for an intake with an explicit ‘In scope’ section before mapping."
        )
    included = field("In scope").removeprefix("- ").rstrip(".")
    excluded = field("Out of scope").removeprefix("- ").rstrip(".")
    default = (
        included.casefold() == "all body sections"
        and excluded.casefold() == "front matter, references and appendices"
    )
    return MapContext(
        scope=MapContext().scope if default else f"{included} Exclusions: {excluded}",
        audience=field("Audience") or MapContext().audience,
        answers={k: v.strip() for k, v in answers.items() if v.strip()},
    )


async def report_files(thread: ChatThread) -> dict[str, Any]:
    values = await load_thread_values(str(thread.id), reader=live_report_reader)
    return values.get("files") or {}


async def attached_source(project: Project, files: Mapping[str, Any]) -> str:
    """The project document is always mounted first, before user attachments."""
    main = await find_main_file(project.id, project.current_revision)
    attached = files.get(attachment_path(main.file_name)) if main else None
    if not attached:
        raise HTTPException(
            409, "Reload the report and start a fresh intake for this document."
        )
    return digest(file_data_to_string(attached))


def selection(files: Mapping[str, Any]) -> ReportMap | None:
    if not files.get(BINDING):
        return None
    binding = ReportMap.model_validate_json(file_data_to_string(files[BINDING]))
    if binding.intake_time != (files.get(INTAKE) or {}).get("modified_at"):
        return None
    return binding


async def write_binding(
    thread: ChatThread, binding: ReportMap, changes: dict[str, Any]
) -> None:
    """The caller holds the same turn claim used by chat."""
    async with get_checkpointer() as saver:
        graph = live_report_reader(saver)
        await graph.aupdate_state(
            thread_config(str(thread.id)),
            {
                "files": {
                    **changes,
                    BINDING: create_file_data(binding.model_dump_json()),
                }
            },
            as_node="__start__",
        )


async def approve_map(
    thread: ChatThread, run_id: uuid.UUID, events: AsyncIterator[ChatEvent]
) -> AsyncIterator[ChatEvent]:
    """Executed inside the detached turn, after it acquired the thread claim."""
    files = await report_files(thread)
    chosen = selection(files)
    if not chosen or chosen.run_id != run_id or not thread.project_id:
        raise HTTPException(
            409, "The intake or selected map changed. Reload the report."
        )
    if chosen.approved and files.get(PLAN):
        return
    project = await get_project_by_id(str(thread.project_id))
    run, state = await load_map(thread.project_id, chosen.revision, run_id)
    if (
        not project
        or project.current_revision != chosen.revision
        or not state.result
        or run.status != WorkflowRunStatus.COMPLETED
        or state.config.source_hash != await source_hash(project)
        or state.config.source_hash != await attached_source(project, files)
    ):
        raise HTTPException(409, "This map is incomplete or outdated.")
    content = {
        "reasoning-map.md": state.result.markdown,
        "reasoning-map.json": state.result.document_map.model_dump_json(
            indent=2, exclude_none=True
        ),
        "author-answers.json": json.dumps(state.config.context.answers),
    }
    await write_binding(
        thread,
        chosen.model_copy(update={"approved": True}),
        {f"{LIVE_REPORT_DIR}/{k}": create_file_data(v) for k, v in content.items()},
    )
    async for event in events:
        yield event


async def report_usage(thread: ChatThread) -> list[UsageRecord]:
    state = col(WorkflowRun.state_json)
    stmt = select(state["usage"]).where(
        col(WorkflowRun.project_id) == thread.project_id,
        col(WorkflowRun.type) == WorkflowRunType.REASONING_MAP,
        state["config"]["report_thread_id"].as_string() == str(thread.id),
    )
    async with get_async_db_session() as session:
        return walk_state_for_usage(list((await session.scalars(stmt)).all()))
