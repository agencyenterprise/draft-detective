"""Approve intake, correct or retry a map, and recover the selection on reload."""

import uuid

from deepagents.backends.utils import file_data_to_string
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException

from lib.agents.live_report_agent import LIVE_REPORT_DIR
from lib.api.auth import get_current_user
from lib.api.services.reasoning_maps import request_map
from lib.models.project import AccessLevel
from lib.models.user import User
from lib.models.workflow_run import WorkflowRunFailureReason, WorkflowRunStatus
from lib.services.chat import turn_claims
from lib.services.live_report_maps import (
    INTAKE,
    ReportMap,
    ReportMapRequest,
    intake_context,
    report_files,
    selection,
    write_binding,
)
from lib.services.live_reports import (
    latest_conversation,
    live_report,
    open_conversation,
)
from lib.services.reasoning_maps import load_map
from lib.services.workflow_runs.service import fail_workflow_run

router = APIRouter(prefix="/api/live-reports/{project_id}/map", tags=["live-reports"])


@router.get("", operation_id="getLiveReportMap")
async def selected_map(
    project_id: uuid.UUID, user: User = Depends(get_current_user)
) -> ReportMap | None:
    project = await live_report(project_id, user)
    thread = await latest_conversation(project.id)
    chosen = selection(await report_files(thread)) if thread else None
    return chosen if chosen and chosen.revision == project.current_revision else None


@router.post("", operation_id="requestLiveReportMap")
async def map_intake(
    project_id: uuid.UUID,
    request: ReportMapRequest,
    background_tasks: BackgroundTasks,
    user: User = Depends(get_current_user),
) -> ReportMap:
    project = await live_report(project_id, user, AccessLevel.WRITE)
    thread = await open_conversation(project, user)
    token = await turn_claims.claim(thread.id)
    if token is None:
        raise HTTPException(
            409, "The report is busy. Try again when its turn finishes."
        )
    try:
        files = await report_files(thread)
        intake = files.get(INTAKE)
        if not intake or intake["modified_at"] != request.intake_time:
            raise HTTPException(409, "The intake changed. Reload before approving it.")
        held = selection(files)
        context = intake_context(file_data_to_string(intake), request.answers)
        parent = None
        correction = request.correction.strip()
        if held and held.revision == project.current_revision:
            run, state = await load_map(
                project.id, project.current_revision, held.run_id
            )
            if request.current_id != held.run_id:
                if (
                    request.current_id is None
                    and not correction
                    and state.config.context == context
                ) or (
                    str(request.current_id) == state.config.parent_id
                    and correction == state.config.correction
                ):
                    return held
                raise HTTPException(
                    409, "The selected map changed. Reload before continuing."
                )
            context = state.config.context
            if (
                correction
                and state.result
                and run.status == WorkflowRunStatus.COMPLETED
            ):
                parent = held.run_id
            elif run.status in (
                WorkflowRunStatus.FAILED,
                WorkflowRunStatus.CANCELLED,
            ) or (run.status == WorkflowRunStatus.COMPLETED and not state.result):
                parent = (
                    uuid.UUID(state.config.parent_id)
                    if state.config.parent_id
                    else None
                )
                correction = state.config.correction
            else:
                return held
        elif request.current_id or correction:
            raise HTTPException(409, "Approve the intake first.")
        started = await request_map(
            project,
            user,
            background_tasks,
            context=context,
            thread_id=thread.id,
            parent_id=parent,
            correction=correction,
        )
        chosen = ReportMap(
            intake_time=request.intake_time,
            revision=project.current_revision,
            run_id=started.run_id,
            reused=started.reused,
        )
        # Invalidate every downstream file together, including notes for IDs
        # that could mean something different in the replacement map.
        clear = {
            p: None
            for p in files
            if p.startswith(f"{LIVE_REPORT_DIR}/") and p != INTAKE
        }
        try:
            await write_binding(thread, chosen, clear)
        except Exception:
            # FastAPI will not dispatch the background task on an error response.
            if not started.reused:
                await fail_workflow_run(
                    str(started.run_id),
                    str(project.id),
                    WorkflowRunFailureReason.UNHANDLED_EXCEPTION,
                    "Could not save the report's map selection.",
                )
            raise
        return chosen
    finally:
        await turn_claims.release(thread.id, token)
