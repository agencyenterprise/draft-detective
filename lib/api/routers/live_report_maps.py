"""Approve intake, correct or retry a map, and recover the selection on reload."""

import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException

from lib.api.auth import get_current_user
from lib.api.services.live_report_maps import select_report_map
from lib.models.project import AccessLevel
from lib.models.user import User
from lib.services.chat import turn_claims
from lib.services.live_report_maps import (
    ReportMap,
    ReportMapRequest,
    report_files,
    selection,
)
from lib.services.live_reports import (
    latest_conversation,
    live_report,
    open_conversation,
)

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
        return await select_report_map(project, thread, user, request, background_tasks)
    finally:
        await turn_claims.release(thread.id, token)
