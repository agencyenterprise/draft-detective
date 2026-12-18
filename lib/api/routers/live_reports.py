"""What the /live-reports page needs beyond /chat's endpoints.

A live report is a ``chat_threads`` row of kind ``live_report``: it is created,
listed, streamed and read back through ``/api/chat``. What /chat has no endpoint
for is the files the orchestrator writes for the user to review, the skill's step
files under ``/live-report/``, and what the report's model calls have cost so far.
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from lib.agents.live_report_agent import LIVE_REPORT_DIR
from lib.agents.llm_usage import thread_cost
from lib.agents.thread_agents import thread_agent
from lib.api.auth import get_current_user
from lib.models.chat_thread import ChatThread, ChatThreadKind
from lib.models.user import User
from lib.services import chat_thread_service
from lib.services.chat.thread_state import list_thread_files, load_thread_values
from lib.services.live_report_projects import ReadState, read_state
from lib.services.workflow_runs.cost.breakdown import CostBreakdown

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


@router.get("/{thread_id}/files", response_model=list[LiveReportFileResponse])
async def list_live_report_files(
    thread_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
) -> list[LiveReportFileResponse]:
    """The files written so far: the step files (``intake.md``,
    ``research-plan.md``…) and the research notes under ``research/``, which the
    page uses to show the research's progress.
    """

    thread = await _live_report(thread_id, current_user)
    files = await list_thread_files(
        str(thread_id),
        LIVE_REPORT_DIR,
        reader=thread_agent(thread.kind).reader,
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


class LiveReportDocumentResponse(BaseModel):
    state: ReadState = Field(
        description=(
            "Where the report stands in its project: missing (never fully uploaded), "
            "reading, failed (couldn't be read) or ready."
        )
    )


@router.get("/{thread_id}/document", response_model=LiveReportDocumentResponse)
async def get_live_report_document(
    thread_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
) -> LiveReportDocumentResponse:
    """Where the live report's document stands, for a page whose start didn't finish:
    whether it can start now, should wait, or has nothing to start from."""

    thread = await _live_report(thread_id, current_user)
    if thread.project_id is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
    return LiveReportDocumentResponse(state=await read_state(thread.project_id))


@router.get("/{thread_id}/cost", response_model=CostBreakdown | None)
async def get_live_report_cost(
    thread_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
) -> CostBreakdown | None:
    """What the report's model calls have cost so far, the orchestrator's and every
    subagent's; none before its first call."""

    thread = await _live_report(thread_id, current_user)
    values = await load_thread_values(
        str(thread_id), reader=thread_agent(thread.kind).reader
    )
    return thread_cost(values)


async def _live_report(thread_id: uuid.UUID, user: User) -> ChatThread:
    thread = await chat_thread_service.get_thread(thread_id=thread_id, user=user)
    if thread.kind != ChatThreadKind.LIVE_REPORT:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Live report not found"
        )
    return thread
