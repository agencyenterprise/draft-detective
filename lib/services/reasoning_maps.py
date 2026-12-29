"""Revision-scoped map history. A pending run already carries its exact inputs."""

import uuid

from fastapi import HTTPException
from langchain_core.messages import messages_from_dict
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlmodel import col

from lib.config.database import get_async_db_session
from lib.models.project import Project
from lib.models.workflow_run import (
    ACTIVE_WORKFLOW_RUN_STATUSES,
    WorkflowRun,
    WorkflowRunPublic,
    WorkflowRunStatus,
)
from lib.services.chat.history import UiMessage, to_ui_messages
from lib.services.projects.service import get_main_document_markdown
from lib.services.workflow_runs.service import get_project_workflow_run_by_type
from lib.workflows.models import WorkflowRunType
from lib.workflows.reasoning_map.failures import map_failure
from lib.workflows.reasoning_map.state import (
    MapContext,
    ReasoningMapConfig,
    ReasoningMapState,
    digest,
)


class MapRun(BaseModel):
    run: WorkflowRunPublic
    context: MapContext
    parent_id: str | None
    model: str
    checked: int
    total: int
    ready: bool


def map_filter(project_id: uuid.UUID, revision: int) -> tuple:
    return (
        col(WorkflowRun.project_id) == project_id,
        col(WorkflowRun.revision) == revision,
        col(WorkflowRun.type) == WorkflowRunType.REASONING_MAP,
    )


async def history(project_id: uuid.UUID, revision: int) -> list[MapRun]:
    state = col(WorkflowRun.state_json)
    checked = (
        select(func.count())
        .select_from(func.jsonb_object_keys(state["findings"]))
        .correlate(WorkflowRun)
        .scalar_subquery()
    )
    stmt = (
        select(
            WorkflowRun,
            state["config"],
            func.jsonb_array_length(state["targets"]),
            checked,
            state["result"]["decisions"].as_string().is_not(None),
            state["errors"][0]["task_name"].as_string(),
            state["errors"][0]["details"]["error_type"].as_string(),
        )
        .where(*map_filter(project_id, revision))
        .order_by(col(WorkflowRun.created_at).desc())
    )
    async with get_async_db_session() as session:
        rows = (await session.execute(stmt)).all()
    summaries = []
    for run, raw, total, count, ready, task, error_type in rows:
        config = ReasoningMapConfig.model_validate(raw)
        public = WorkflowRunPublic.model_validate(run)
        # Older runs recorded only the missing output in failure_message.
        if public.status == WorkflowRunStatus.FAILED:
            public.failure_message = (
                map_failure(task, error_type) or public.failure_message
            )
        summaries.append(
            MapRun(
                run=public,
                context=config.context,
                parent_id=config.parent_id,
                model=config.mapping_model,
                checked=count,
                total=total or 0,
                ready=ready and run.status == WorkflowRunStatus.COMPLETED,
            )
        )
    return summaries


async def load_map(
    project_id: uuid.UUID, revision: int, run_id: uuid.UUID
) -> tuple[WorkflowRun, ReasoningMapState]:
    # Load the conversation only when the user opens it.
    state = col(WorkflowRun.state_json).op("-")("messages")
    stmt = select(WorkflowRun, state).where(
        *map_filter(project_id, revision), col(WorkflowRun.id) == run_id
    )
    async with get_async_db_session() as session:
        row = (await session.execute(stmt)).one_or_none()
    if row is None:
        raise HTTPException(404, "Map not found.")
    return row[0], ReasoningMapState.model_validate(row[1])


class MapConversation(BaseModel):
    messages: list[UiMessage]


async def load_conversation(
    project_id: uuid.UUID, revision: int, run_id: uuid.UUID
) -> MapConversation:
    state = col(WorkflowRun.state_json)
    stmt = select(state["messages"]).where(
        *map_filter(project_id, revision), col(WorkflowRun.id) == run_id
    )
    async with get_async_db_session() as session:
        row = (await session.execute(stmt)).one_or_none()
    if row is None:
        raise HTTPException(404, "Map not found.")
    return MapConversation(messages=to_ui_messages(messages_from_dict(row[0] or [])))


async def source_hash(project: Project) -> str:
    processing = await get_project_workflow_run_by_type(
        str(project.id), WorkflowRunType.DOCUMENT_PROCESSING, project.current_revision
    )
    if processing and processing.status == WorkflowRunStatus.COMPLETED:
        text = await get_main_document_markdown(
            str(project.id), project.current_revision
        )
        if text and text.strip():
            return digest(text)
    raise HTTPException(409, "Wait for the main document to finish processing.")


def same_request(a: ReasoningMapConfig, b: ReasoningMapConfig) -> bool:
    ignored = {"report_thread_id"}
    return a.model_dump(exclude=ignored) == b.model_dump(exclude=ignored)


async def reserve(
    project: Project,
    config: ReasoningMapConfig,
    regenerate: bool,
    *,
    started_by: uuid.UUID,
) -> tuple[WorkflowRun, bool]:
    """Hold the project row through matching and insertion. All map starts pass here."""
    state = col(WorkflowRun.state_json)
    candidates = (
        select(
            WorkflowRun,
            state["config"],
            state["result"]["decisions"].as_string().is_not(None),
        )
        .where(
            *map_filter(project.id, project.current_revision),
            col(WorkflowRun.status).in_(
                [*ACTIVE_WORKFLOW_RUN_STATUSES, WorkflowRunStatus.COMPLETED]
            ),
        )
        .order_by(col(WorkflowRun.created_at).desc())
    )
    async with get_async_db_session() as session:
        current = await session.scalar(
            select(col(Project.current_revision))
            .where(col(Project.id) == project.id)
            .with_for_update()
        )
        if current != project.current_revision:
            raise HTTPException(409, "The revision changed. Reload the project.")
        reusable = None
        for run, raw, ready in (await session.execute(candidates)).all():
            matches = same_request(config, ReasoningMapConfig.model_validate(raw))
            if run.status in ACTIVE_WORKFLOW_RUN_STATUSES:
                if matches:
                    return run, False
                raise HTTPException(
                    409,
                    "Another map is running with different inputs. Try again when it finishes.",
                )
            if matches and ready and not regenerate and reusable is None:
                reusable = run
        if reusable is not None:
            return reusable, False
        run = WorkflowRun(
            id=uuid.uuid4(),
            project_id=project.id,
            revision=project.current_revision,
            type=config.type,
            status=WorkflowRunStatus.PENDING,
            langgraph_thread_id=str(uuid.uuid4()),
            state_json=ReasoningMapState(config=config).model_dump(mode="json"),
            started_by_user_id=started_by,
            config_json=config.model_dump(mode="json"),
        )
        session.add(run)
        await session.commit()
        await session.refresh(run)
        return run, True
