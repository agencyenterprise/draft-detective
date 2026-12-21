"""What the /live-reports page needs, by live report.

A live report is a project of kind ``live_report`` (``lib/services/live_reports.py``):
every route here takes the project's id and checks it first. Its agent talks in a
conversation of the project, which the page opens here and then streams through
``/api/chat``. Here too: the files the orchestrator writes for the user to review,
under ``/live-report/``, where the report stands in its project, and what its model
calls have cost so far. A live report is deleted as its project is.
"""

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from lib.agents.live_report_agent import LIVE_REPORT_DIR
from lib.agents.thread_agents import thread_agent
from lib.api.auth import get_current_user
from lib.api.routers.chat import ChatThreadResponse
from lib.models.chat_thread import ChatThread
from lib.models.project import AccessLevel
from lib.models.user import User
from lib.services.chat.thread_state import list_thread_files, load_thread_values
from lib.services.chat_thread_service import ThreadCursor
from lib.services.live_report_maps import report_usage
from lib.services.live_reports import (
    LiveReportSummary,
    ReadState,
    latest_conversation,
    list_live_reports,
    live_report,
    open_conversation,
    read_state,
)
from lib.services.workflow_runs.cost.breakdown import CostBreakdown, UsageRecord
from lib.services.workflow_runs.cost.pricing import compute_cost

router = APIRouter(prefix="/api/live-reports", tags=["live-reports"])


class LiveReportFileResponse(BaseModel):
    """One of the files, as it stands now. ``name`` is relative to the live
    report's folder: ``intake.md``, or ``research/F1.md`` for a research note."""

    name: str
    content: str
    modified_at: str | None = Field(
        default=None,
        description="When the agent last wrote it (ISO 8601): the page orders revisions by it.",
    )


class LiveReportDocumentResponse(BaseModel):
    state: ReadState = Field(
        description=(
            "Where the report stands in its project: missing (never fully uploaded), "
            "reading, failed (couldn't be read) or ready."
        )
    )


@router.get("", response_model=list[LiveReportSummary])
async def list_live_reports_endpoint(
    search: str | None = Query(
        default=None,
        max_length=200,
        description="Only live reports whose title contains every word, ignoring case.",
    ),
    limit: int | None = Query(
        default=None, ge=1, le=100, description="A page of at most this many."
    ),
    after_updated_at: datetime | None = Query(
        default=None, description="With after_id: start after this live report."
    ),
    after_id: uuid.UUID | None = Query(default=None),
    current_user: User = Depends(get_current_user),
) -> list[LiveReportSummary]:
    """The user's live reports, most recent activity first, a page at a time."""

    if (after_updated_at is None) != (after_id is None):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="after_updated_at and after_id go together.",
        )
    after = (
        ThreadCursor(last_updated_at=after_updated_at, id=after_id)
        if after_updated_at is not None and after_id is not None
        else None
    )
    return await list_live_reports(
        current_user, search=search, limit=limit, after=after
    )


@router.post("/{project_id}/conversation", response_model=ChatThreadResponse)
async def open_live_report_conversation(
    project_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
) -> ChatThread:
    """The conversation the live report's agent talks in, created the first time the
    live report is opened; the page streams its turns through ``/api/chat``."""

    project = await live_report(project_id, current_user, AccessLevel.WRITE)
    return await open_conversation(project, current_user)


@router.get("/{project_id}/files", response_model=list[LiveReportFileResponse])
async def list_live_report_files(
    project_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
) -> list[LiveReportFileResponse]:
    """The files written so far: the step files (``intake.md``,
    ``research-plan.md``…) and the research notes under ``research/``, which the
    page uses to show the research's progress. None before the first turn.
    """

    await live_report(project_id, current_user)
    thread = await latest_conversation(project_id)
    if thread is None:
        return []
    files = await list_thread_files(
        str(thread.id), LIVE_REPORT_DIR, reader=thread_agent(thread.kind).reader
    )
    prefix = LIVE_REPORT_DIR.rstrip("/") + "/"
    return [
        LiveReportFileResponse(
            name=path.removeprefix(prefix),
            content=file.content,
            modified_at=file.modified_at,
        )
        for path, file in files.items()
    ]


@router.get("/{project_id}/document", response_model=LiveReportDocumentResponse)
async def get_live_report_document(
    project_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
) -> LiveReportDocumentResponse:
    """Where the live report's report stands, for a page whose start didn't finish:
    whether it can start now, should wait, or has nothing to start from."""

    await live_report(project_id, current_user)
    return LiveReportDocumentResponse(state=await read_state(project_id))


@router.get("/{project_id}/cost", response_model=CostBreakdown | None)
async def get_live_report_cost(
    project_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
) -> CostBreakdown | None:
    """What the report's model calls have cost so far, the orchestrator's and every
    subagent's; none before its first call."""

    await live_report(project_id, current_user)
    thread = await latest_conversation(project_id)
    if thread is None:
        return None
    values = await load_thread_values(
        str(thread.id), reader=thread_agent(thread.kind).reader
    )
    records = [
        UsageRecord.model_validate(r) for r in (values.get("llm_usage") or {}).values()
    ]
    return compute_cost([*records, *await report_usage(thread)])
