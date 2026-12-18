"""Select a project map while the caller holds the Live Report turn claim."""

import uuid
from typing import Any

from deepagents.backends.utils import file_data_to_string
from fastapi import BackgroundTasks, HTTPException
from pydantic import BaseModel

from lib.agents.live_report_agent import LIVE_REPORT_DIR
from lib.api.services.reasoning_maps import request_map
from lib.models.chat_thread import ChatThread
from lib.models.project import Project
from lib.models.user import User
from lib.models.workflow_run import WorkflowRunFailureReason, WorkflowRunStatus
from lib.services.live_report_maps import (
    BINDING,
    INTAKE,
    ReportMap,
    ReportMapRequest,
    attached_source,
    intake_context,
    report_files,
    selection,
    write_binding,
)
from lib.services.reasoning_maps import load_map
from lib.services.workflow_runs.service import fail_workflow_run
from lib.workflows.reasoning_map.state import MapContext, ReasoningMapConfig


class MapInputs(BaseModel):
    context: MapContext
    parent_id: uuid.UUID | None = None
    correction: str = ""


def _replays_selection(
    request: ReportMapRequest, context: MapContext, config: ReasoningMapConfig
) -> bool:
    correction = request.correction.strip()
    if request.current_id is None:
        return not correction and context == config.context
    return (
        str(request.current_id) == config.parent_id and correction == config.correction
    )


async def _choose(
    project: Project, request: ReportMapRequest, files: dict[str, Any]
) -> ReportMap | MapInputs:
    intake = files.get(INTAKE)
    if not intake or intake["modified_at"] != request.intake_time:
        raise HTTPException(409, "The intake changed. Reload before approving it.")
    context = intake_context(file_data_to_string(intake), request.answers)
    held = selection(files)
    if not held:
        if request.current_id or request.correction.strip():
            raise HTTPException(409, "Approve the intake first.")
        # Never clear a pre-workflow report's existing work on intake approval.
        if not files.get(BINDING) and any(
            p.startswith(f"{LIVE_REPORT_DIR}/") and p != INTAKE for p in files
        ):
            raise HTTPException(409, "This older report needs a fresh conversation.")
        return MapInputs(context=context)
    if held.revision != project.current_revision:
        raise HTTPException(409, "The document changed. Reload the report.")
    return await _continue_selection(project, held, request, context)


async def _continue_selection(
    project: Project, held: ReportMap, request: ReportMapRequest, context: MapContext
) -> ReportMap | MapInputs:
    run, state = await load_map(project.id, project.current_revision, held.run_id)
    config = state.config
    if request.current_id != held.run_id:
        if _replays_selection(request, context, config):
            return held
        raise HTTPException(409, "The selected map changed. Reload before continuing.")
    if run.status == WorkflowRunStatus.COMPLETED and state.result:
        if correction := request.correction.strip():
            return MapInputs(
                context=config.context, parent_id=held.run_id, correction=correction
            )
        return held
    if run.status in (
        WorkflowRunStatus.FAILED,
        WorkflowRunStatus.CANCELLED,
        WorkflowRunStatus.COMPLETED,
    ):
        return MapInputs(
            context=config.context,
            parent_id=uuid.UUID(config.parent_id) if config.parent_id else None,
            correction=config.correction,
        )
    return held


async def _bind(
    thread: ChatThread, project: Project, chosen: ReportMap, files: dict[str, Any]
) -> None:
    # Notes and plans refer to IDs specific to the previous map.
    clear = {
        p: None for p in files if p.startswith(f"{LIVE_REPORT_DIR}/") and p != INTAKE
    }
    try:
        await write_binding(thread, chosen, clear)
    except Exception:
        # FastAPI will not dispatch the background task on an error response.
        if not chosen.reused:
            await fail_workflow_run(
                str(chosen.run_id),
                str(project.id),
                WorkflowRunFailureReason.UNHANDLED_EXCEPTION,
                "Could not save the report's map selection.",
            )
        raise


async def select_report_map(
    project: Project,
    thread: ChatThread,
    user: User,
    request: ReportMapRequest,
    tasks: BackgroundTasks,
) -> ReportMap:
    files = await report_files(thread)
    inputs = await _choose(project, request, files)
    if isinstance(inputs, ReportMap):
        return inputs
    started = await request_map(
        project,
        user,
        tasks,
        context=inputs.context,
        attachment_hash=await attached_source(project, files),
        thread_id=thread.id,
        parent_id=inputs.parent_id,
        correction=inputs.correction,
    )
    chosen = ReportMap(
        intake_time=request.intake_time,
        revision=project.current_revision,
        run_id=started.run_id,
        reused=started.reused,
    )
    await _bind(thread, project, chosen, files)
    return chosen
