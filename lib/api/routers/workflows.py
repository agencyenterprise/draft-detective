import asyncio
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from pydantic import BaseModel

from lib.api.auth import get_current_user, get_current_user_optional
from lib.api.models import (
    ApproveGateResponse,
    CancelWorkflowResponse,
    StartMultipleWorkflowsRequest,
    StartMultipleWorkflowsResponse,
    StartWorkflowResponse,
)
from lib.api.services.workflow_runner import (
    approve_project_gate,
    start_multiple_workflow_runs,
    start_workflow_run,
)
from lib.models.project import AccessLevel
from lib.models.user import User
from lib.models.workflow_run import WorkflowRun, WorkflowRunStatus
from lib.services.projects.service import get_project_access
from lib.services.workflow_runs.access import (
    get_accessible_workflow_run,
    load_authorized_run_state,
)
from lib.services.workflow_runs.public_state import without_file_paths
from lib.services.workflow_runs.service import (
    WorkflowRunDetail,
    build_workflow_run_detail,
    cancel_workflow_run,
)
from lib.workflows.models import WorkflowGate, WorkflowRunType
from lib.workflows.registry import is_available_workflow_type
from lib.workflows.workflow_types import WorkflowConfig

router = APIRouter(tags=["workflows"])


class RawWorkflowStateResponse(BaseModel):
    """A run's persisted state as stored, minus the server's file paths."""

    workflow_run_id: str
    type: str
    state_json: dict[str, Any] | None


def _assert_workflow_type_still_exists(run: WorkflowRun) -> None:
    """404 for a run whose workflow no longer exists.

    Retired types are filtered out of the project listings, so serving them here
    would be the one way to reach a run the rest of the API pretends is gone —
    and `WorkflowRunDetail.run.type` cannot even serialize once the enum member
    is dropped.
    """
    if not is_available_workflow_type(run.type):
        raise HTTPException(
            status_code=404,
            detail=f"Workflow type '{run.type}' is no longer available",
        )


async def _readable_run_with_state(
    workflow_run_id: str, user: User | None, share_token: str | None
) -> WorkflowRun:
    """The run with its state, once the caller may read its project.

    Metadata first, authorize, only then pay for the payload: state_json is
    deferred and runs to several MB, so loading it up front would let anyone
    holding a stale run id (say, after a share link is revoked) force that read
    repeatedly and get a 403 for it.
    """
    run = await get_accessible_workflow_run(workflow_run_id, user, share_token)
    _assert_workflow_type_still_exists(run)
    if share_token and run.type == WorkflowRunType.REASONING_MAP:
        # Mapping context can include private answers supplied at intake.
        # Match the authenticated project map routes even on raw-state reads.
        await get_project_access(str(run.project_id), user)
    return await load_authorized_run_state(run, user)


@router.post("/api/workflows/start", response_model=StartWorkflowResponse)
async def start_workflow(
    request: WorkflowConfig,
    background_tasks: BackgroundTasks,
    user: User = Depends(get_current_user),
):
    """Start a workflow"""

    workflow_run_id = await start_workflow_run(
        config=request, user=user, background_tasks=background_tasks
    )

    return StartWorkflowResponse(
        project_id=request.project_id,
        workflow_run_id=workflow_run_id,
        type=request.type,
        message=f"Workflow started. Track progress by polling the workflow result endpoint `/api/workflows/{workflow_run_id}`.",
    )


@router.post(
    "/api/workflows/start-multiple", response_model=StartMultipleWorkflowsResponse
)
async def start_multiple_workflows(
    request: StartMultipleWorkflowsRequest,
    background_tasks: BackgroundTasks,
    user: User = Depends(get_current_user),
):
    """Start multiple workflow analyses for a project."""

    workflow_run_ids = await start_multiple_workflow_runs(
        workflow_types=request.workflow_types,
        request=request,
        user=user,
        background_tasks=background_tasks,
    )

    return StartMultipleWorkflowsResponse(
        project_id=request.project_id,
        types=request.workflow_types,
        workflow_run_ids=workflow_run_ids,
        message="Workflows started. Track progress by polling `/api/project/{project_id}/overview`.",
    )


@router.get("/api/workflows/{workflow_run_id}", response_model=WorkflowRunDetail)
async def get_workflow_state(
    workflow_run_id: str,
    include_state: bool = Query(
        default=True,
        description=(
            "Include `state`. Views that render a run from its issues need only "
            "its cost and state status, and some states reach several MB."
        ),
    ),
    include_messages: bool = Query(
        default=True,
        description=(
            "Include the agent transcripts: `state.messages` and the "
            "`messages` each result item keeps."
        ),
    ),
    share_token: str | None = Query(
        default=None,
        description="Share token, for viewers reading the project through a share link.",
    ),
    current_user: User | None = Depends(get_current_user_optional),
):
    """Get one run with its state and cost."""

    run = await _readable_run_with_state(workflow_run_id, current_user, share_token)
    return await build_workflow_run_detail(
        run, include_state=include_state, include_messages=include_messages
    )


@router.get(
    "/api/workflows/{workflow_run_id}/raw-state",
    response_model=RawWorkflowStateResponse,
)
async def get_workflow_raw_state(
    workflow_run_id: str,
    share_token: str | None = Query(
        default=None,
        description="Share token, for viewers reading the project through a share link.",
    ),
    current_user: User | None = Depends(get_current_user_optional),
):
    """The run's persisted state, bypassing the state model.

    Returned as stored, except that file records lose their storage paths.

    Served on its own route rather than inlined into the run listings: payloads
    reach several MB, and this is only ever needed for the one run a user is
    looking at. The UI offers it when a run's state no longer validates against
    the current model, so the data is still recoverable after an assessment
    changes shape.

    Authorized through `get_project_access` rather than ownership alone, so the
    escape hatch works on a share link too. A shared viewer is already served
    this run's parsed state in the project response; that it is unreadable is a
    parsing failure, not a narrower grant.
    """
    run = await _readable_run_with_state(workflow_run_id, current_user, share_token)

    # Off the event loop: the walk is pure Python and states reach several MB.
    state_json = await asyncio.to_thread(without_file_paths, run.state_json)

    # `run.type` is a raw str when loaded from the DB (SQLModel skips validation
    # on table models) but a WorkflowRunType when built in Python, and
    # `str(WorkflowRunType.X)` is "WorkflowRunType.X", not the slug. Take .value
    # when it is there so the response always carries the persisted slug.
    return RawWorkflowStateResponse(
        workflow_run_id=str(run.id),
        type=getattr(run.type, "value", run.type),
        state_json=state_json,
    )


@router.post(
    "/api/projects/{project_id}/gates/{gate}/approve",
    response_model=ApproveGateResponse,
)
async def approve_project_gate_endpoint(
    project_id: str,
    gate: WorkflowGate,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
):
    """
    Approve a workflow gate for the project's current revision.

    Records the approval and schedules every run in AWAITING_APPROVAL that
    was waiting on this gate (e.g. Claim Reference Validation behind the
    reference review). Approving an already-approved gate is a no-op.
    """
    project, _ = await get_project_access(
        project_id, user=current_user, required_level=AccessLevel.WRITE
    )

    released = await approve_project_gate(project, gate, current_user, background_tasks)

    return ApproveGateResponse(
        gate=gate,
        revision=project.current_revision,
        released_workflow_run_ids=released,
    )


@router.post(
    "/api/workflow-runs/{workflow_run_id}/cancel",
    response_model=CancelWorkflowResponse,
)
async def cancel_workflow_run_endpoint(
    workflow_run_id: str,
    current_user: User = Depends(get_current_user),
):
    """
    Cancel a workflow run that is pending or running.

    Cascades cancellation to any active workflow runs that have the cancelled
    workflow as a required dependency.
    """
    workflow_run = await get_accessible_workflow_run(
        workflow_run_id, current_user, required_level=AccessLevel.WRITE
    )

    if workflow_run.status == WorkflowRunStatus.COMPLETED:
        raise HTTPException(
            status_code=400,
            detail="Cannot cancel a workflow that has already completed",
        )

    if workflow_run.status == WorkflowRunStatus.FAILED:
        raise HTTPException(
            status_code=400,
            detail="Cannot cancel a workflow that has already failed",
        )

    if workflow_run.status == WorkflowRunStatus.CANCELLED:
        return CancelWorkflowResponse(
            message="Already cancelled",
            workflow_run_id=workflow_run_id,
        )

    await cancel_workflow_run(workflow_run_id, str(workflow_run.project_id))

    return CancelWorkflowResponse(
        message="Workflow cancellation requested",
        workflow_run_id=workflow_run_id,
    )
