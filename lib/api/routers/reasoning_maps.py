"""Map reads are project-scoped. Only the current revision accepts new runs."""

import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field

from lib.api.auth import get_current_user, require_admin
from lib.api.services.reasoning_maps import MapStart, request_map
from lib.models.project import AccessLevel
from lib.models.user import User
from lib.models.workflow_run import WorkflowRunStatus
from lib.services.projects.service import get_project_access
from lib.services.reasoning_maps import (
    MapConversation,
    MapRun,
    history,
    load_conversation,
    load_map,
)
from lib.services.workflow_runs.cost.breakdown import CostBreakdown
from lib.services.workflow_runs.cost.extractor import walk_state_for_usage
from lib.services.workflow_runs.cost.pricing import compute_cost
from lib.workflows.reasoning_map.state import MapContext, MapResult

router = APIRouter(
    prefix="/api/project/{project_id}/reasoning-maps", tags=["reasoning-maps"]
)


class MapRequest(BaseModel):
    revision: int = Field(ge=1)
    regenerate: bool = False


class MapDetail(BaseModel):
    result: MapResult
    findings: dict[str, str]
    cost: CostBreakdown | None


@router.post("", operation_id="generateReasoningMap")
async def generate_map(
    project_id: uuid.UUID,
    request: MapRequest,
    background_tasks: BackgroundTasks,
    user: User = Depends(get_current_user),
) -> MapStart:
    project, _ = await get_project_access(
        str(project_id), user, required_level=AccessLevel.WRITE
    )
    if request.revision != project.current_revision:
        raise HTTPException(409, "Only the current revision can be mapped.")
    return await request_map(
        project,
        user,
        background_tasks,
        context=MapContext(),
        regenerate=request.regenerate,
    )


@router.get("", operation_id="listReasoningMaps")
async def list_maps(
    project_id: uuid.UUID, revision: int, user: User = Depends(get_current_user)
) -> list[MapRun]:
    await get_project_access(str(project_id), user)
    return await history(project_id, revision)


@router.get("/{run_id}", operation_id="readReasoningMap")
async def read_map(
    project_id: uuid.UUID,
    revision: int,
    run_id: uuid.UUID,
    user: User = Depends(get_current_user),
) -> MapDetail:
    await get_project_access(str(project_id), user)
    run, state = await load_map(project_id, revision, run_id)
    if run.status != WorkflowRunStatus.COMPLETED or not state.result:
        raise HTTPException(409, "This map has not passed all checks.")
    return MapDetail(
        result=state.result,
        findings=state.findings,
        cost=compute_cost(walk_state_for_usage(state.usage)),
    )


@router.get("/{run_id}/conversation", operation_id="readReasoningMapConversation")
async def read_map_conversation(
    project_id: uuid.UUID,
    revision: int,
    run_id: uuid.UUID,
    user: User = Depends(require_admin),
) -> MapConversation:
    await get_project_access(str(project_id), user)
    return await load_conversation(project_id, revision, run_id)
