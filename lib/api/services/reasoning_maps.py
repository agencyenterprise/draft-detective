"""Start or join a mapping workflow from either project or report actions."""

import uuid

from fastapi import BackgroundTasks, HTTPException
from pydantic import BaseModel

from lib.api.services.workflow_runner import _assert_api_key_available
from lib.models.project import Project
from lib.models.user import User
from lib.models.workflow_run import WorkflowRunStatus
from lib.services.reasoning_maps import load_map, reserve, source_hash
from lib.workflows.reasoning_map.state import MapContext, ReasoningMapConfig
from lib.workflows.runner import run_workflow_with_dependency_check


class MapStart(BaseModel):
    run_id: uuid.UUID
    reused: bool


async def request_map(
    project: Project,
    user: User,
    tasks: BackgroundTasks,
    *,
    context: MapContext,
    regenerate: bool = False,
    attachment_hash: str | None = None,
    thread_id: uuid.UUID | None = None,
    parent_id: uuid.UUID | None = None,
    correction: str = "",
) -> MapStart:
    config = ReasoningMapConfig(
        project_id=str(project.id),
        source_hash=await source_hash(project),
        context=context,
        report_thread_id=str(thread_id) if thread_id else None,
        parent_id=str(parent_id) if parent_id else None,
        correction=correction,
    )
    if attachment_hash is not None and attachment_hash != config.source_hash:
        raise HTTPException(
            409, "The document changed. Start a fresh intake before mapping."
        )
    if parent_id:
        parent, previous = await load_map(
            project.id, project.current_revision, parent_id
        )
        if (
            parent.status != WorkflowRunStatus.COMPLETED
            or not previous.result
            or previous.config.source_hash != config.source_hash
            or previous.config.context != context
        ):
            raise HTTPException(
                409, "The original map is no longer valid for this request."
            )
    _assert_api_key_available(user, True)
    run, created = await reserve(project, config, regenerate, started_by=user.id)
    if created:
        tasks.add_task(
            run_workflow_with_dependency_check,
            config=config,
            thread_id=run.langgraph_thread_id,
            workflow_run_id=str(run.id),
            user=user,
            revision=run.revision,
        )
    return MapStart(run_id=run.id, reused=not created)
