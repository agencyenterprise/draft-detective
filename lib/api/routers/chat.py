"""Everything the /chat page needs from the backend, scoped to the signed-in user.
It backs the /live-reports page's threads too: a thread's ``kind`` picks its agent
(``lib/agents/thread_agents.py``).

Two halves in one router. The thread index backs the assistant-ui thread list:
``chat_threads`` rows with owner, title and archived flag. The conversation
itself is read from the LangGraph checkpointer, keyed by the thread id. The
agent-facing half is what talks to a model on the page's behalf: the model
picker, the skill list for slash commands, the streamed turn itself, thread
titles, and attachment text.
"""

import uuid
from datetime import datetime
from typing import Any

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Response,
    UploadFile,
    status,
)
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from lib.agents.chat_agent import (
    CHAT_MODELS,
    DEFAULT_CHAT_MODEL,
    chat_skill_catalogue,
    resolve_chat_model,
    run_chat_turn,
)
from lib.agents.thread_agents import thread_agent
from lib.api.auth import get_current_user
from lib.models.chat_thread import ChatThread, ChatThreadKind
from lib.models.user import User
from lib.services import chat_thread_service
from lib.services.chat import turn_claims
from lib.services.chat.detached_turn import TurnAlreadyRunning, start_turn
from lib.services.chat.events import detached_event
from lib.services.chat.extract import (
    EmptyDocumentError,
    UnreadableDocumentError,
    UnsupportedDocumentError,
    extract_markdown,
)
from lib.services.chat.history import ATTACHMENTS_DIR, ChatAttachment, to_ui_messages
from lib.services.chat.messages import ChatTurnMessage
from lib.services.chat.sse import sse_stream
from lib.services.chat.thread_state import (
    ThreadReader,
    delete_thread_state,
    load_thread_messages,
    read_thread_file,
)
from lib.services.chat.title import generate_title
from lib.services.chat_thread_service import ThreadCursor
from lib.services.converters.archive_limits import ArchiveTooLargeError
from lib.services.live_report_projects import (
    DocumentNotReady,
    live_report_project,
    project_document,
)
from lib.services.projects.service import delete_project
from lib.services.users import get_user_decrypted_api_key

router = APIRouter(prefix="/api/chat", tags=["chat"])

# Why a live report's first turn can't start yet, by where its document stands.
NOT_READY = {
    "reading": "The report is still being read. Try again in a moment.",
    "missing": "The report never finished uploading. Start a new live report from it.",
    "failed": (
        "The report couldn't be read. Start a new live report from a PDF or DOCX "
        "that opens."
    ),
}

# Sent with a 409 while another turn runs on the thread (``turn_claims.claim``).
STILL_ANSWERING = "Draft Detective is still answering in this thread."


class ChatThreadResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: ChatThreadKind
    project_id: uuid.UUID | None = Field(
        default=None,
        description="A live report's project: its document, files and images.",
    )
    title: str | None
    is_archived: bool
    is_running: bool = Field(
        description="Whether a turn is running on the thread now, on any worker."
    )
    created_at: datetime
    last_updated_at: datetime


class CreateThreadRequest(BaseModel):
    title: str | None = None
    kind: ChatThreadKind = Field(
        default=ChatThreadKind.CHAT,
        description="Which agent the thread talks to; fixed for the thread's life.",
    )
    project_id: uuid.UUID | None = Field(
        default=None,
        description=(
            "A live report's project (kind `live_report`), which its document was "
            "uploaded to and processed in; required for a live report, and only "
            "for one. Its first turn reads the document from it."
        ),
    )


class UpdateThreadRequest(BaseModel):
    title: str | None = None
    is_archived: bool | None = None


class ThreadFileResponse(BaseModel):
    path: str
    content: str


class ChatModelResponse(BaseModel):
    id: str
    name: str
    is_default: bool


class ChatSkillResponse(BaseModel):
    name: str
    description: str


class ChatStreamRequest(BaseModel):
    message: str = Field(default="", description="The user's new message.")
    message_id: str | None = Field(
        default=None,
        max_length=100,
        description="The id the page shows the message under; stored as given.",
    )
    attachments: list[ChatAttachment] = Field(
        default_factory=list,
        description="Documents attached to this message, already converted to text.",
    )
    model: str | None = Field(
        default=None, description="A model id from GET /api/chat/models."
    )


class GenerateTitleRequest(BaseModel):
    messages: list[ChatTurnMessage]


class ExtractResponse(BaseModel):
    text: str


# --- Thread index ------------------------------------------------------------


@router.get("/threads", response_model=list[ChatThreadResponse])
async def list_threads(
    kind: ChatThreadKind = Query(
        default=ChatThreadKind.CHAT, description="Each page lists its own kind."
    ),
    search: str | None = Query(
        default=None,
        max_length=200,
        description="Only threads whose title contains every word, ignoring case.",
    ),
    limit: int | None = Query(
        default=None, ge=1, le=100, description="A page of at most this many."
    ),
    after_updated_at: datetime | None = Query(
        default=None,
        description="With after_id: list the threads after this one, the last of the previous page.",
    ),
    after_id: uuid.UUID | None = Query(
        default=None, description="With after_updated_at: the last thread's id."
    ),
    current_user: User = Depends(get_current_user),
) -> list[ChatThread]:
    if (after_updated_at is None) != (after_id is None):
        raise HTTPException(
            status_code=422,
            detail="after_updated_at and after_id go together: both or neither.",
        )
    after = (
        ThreadCursor(last_updated_at=after_updated_at, id=after_id)
        if after_updated_at is not None and after_id is not None
        else None
    )
    return list(
        await chat_thread_service.list_threads(
            user=current_user, kind=kind, search=search, limit=limit, after=after
        )
    )


@router.post("/threads", response_model=ChatThreadResponse)
async def create_thread(
    request: CreateThreadRequest,
    current_user: User = Depends(get_current_user),
) -> ChatThread:
    # A live report keeps its document in a project, and only a live report does.
    if (request.kind == ChatThreadKind.LIVE_REPORT) != (request.project_id is not None):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="A live report needs its project, and only a live report has one.",
        )
    if request.project_id is not None:
        await live_report_project(request.project_id, current_user)
    return await chat_thread_service.create_thread(
        user=current_user,
        title=request.title,
        kind=request.kind,
        project_id=request.project_id,
    )


@router.get("/threads/{thread_id}", response_model=ChatThreadResponse)
async def get_thread(
    thread_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
) -> ChatThread:
    """One thread; the page polls it while a turn runs (``is_running``)."""

    return await chat_thread_service.get_thread(thread_id=thread_id, user=current_user)


@router.patch("/threads/{thread_id}", response_model=ChatThreadResponse)
async def update_thread(
    thread_id: uuid.UUID,
    request: UpdateThreadRequest,
    current_user: User = Depends(get_current_user),
) -> ChatThread:
    thread: ChatThread | None = None
    if request.title is not None:
        thread = await chat_thread_service.rename_thread(
            thread_id=thread_id, user=current_user, title=request.title
        )
    if request.is_archived is not None:
        thread = await chat_thread_service.set_archived(
            thread_id=thread_id, user=current_user, is_archived=request.is_archived
        )
    if thread is None:
        thread = await chat_thread_service.get_thread(
            thread_id=thread_id, user=current_user
        )
    return thread


@router.delete("/threads/{thread_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_thread(
    thread_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
) -> Response:
    """Remove the index row and the checkpointed conversation behind it. A live
    report goes with its project: deleting the project deletes it."""

    thread = await chat_thread_service.get_thread(
        thread_id=thread_id, user=current_user
    )
    if thread.project_id is not None:
        await delete_project(str(thread.project_id), current_user)
    else:
        await chat_thread_service.delete_thread(thread_id=thread_id, user=current_user)
        await delete_thread_state(str(thread_id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- The conversation ----------------------------------------------------------


@router.get("/threads/{thread_id}/messages", response_model=list[dict[str, Any]])
async def list_messages(
    thread_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
) -> list[dict[str, Any]]:
    """The thread's messages from the checkpointer, in the shape the page renders."""

    thread = await chat_thread_service.get_thread(
        thread_id=thread_id, user=current_user
    )
    reader = thread_agent(thread.kind).reader
    return to_ui_messages(await load_thread_messages(str(thread_id), reader=reader))


@router.get("/threads/{thread_id}/files", response_model=ThreadFileResponse)
async def read_thread_file_content(
    thread_id: uuid.UUID,
    path: str = Query(
        description="A path in the thread's filesystem, e.g. /attachments/draft.md"
    ),
    current_user: User = Depends(get_current_user),
) -> ThreadFileResponse:
    """An attachment from the agent's filesystem for this thread.

    Only ``/attachments/`` is served. The same filesystem holds the mounted
    skills and whatever the agent wrote; those are not the page's to read.
    """

    if not path.startswith(f"{ATTACHMENTS_DIR}/"):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="File not found"
        )
    thread = await chat_thread_service.get_thread(
        thread_id=thread_id, user=current_user
    )
    reader = thread_agent(thread.kind).reader
    content = await read_thread_file(str(thread_id), path, reader=reader)
    if content is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="File not found"
        )
    return ThreadFileResponse(path=path, content=content)


@router.post(
    "/threads/{thread_id}/stream",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/event-stream": {}}}},
)
async def stream_chat_turn(
    thread_id: uuid.UUID,
    request: ChatStreamRequest,
    current_user: User = Depends(get_current_user),
) -> StreamingResponse:
    """Answer a new user message, streamed as server-sent events.

    The thread's history is the checkpointer's; only the new message travels.
    Each ``data:`` frame is one JSON event: ``text`` and ``reasoning`` deltas,
    ``tool`` calls, ``tool_result``s, or a terminal ``error``. Comment lines are
    heartbeats.

    The turn runs detached from this request (``detached_turn``): a client that
    goes away stops only its stream, and the turn keeps running and
    checkpointing. A stream that has to end before the turn does ends with a
    ``detached`` event. 409 while another turn runs on the thread.
    """

    if not request.message.strip() and not request.attachments:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="A message needs text or an attachment.",
        )
    thread = await chat_thread_service.touch_thread(
        thread_id=thread_id, user=current_user
    )

    agent = thread_agent(thread.kind)
    # A live report's first turn reads its report from the project, before anything
    # the message attaches.
    attachments = [
        *await _first_turn_document(thread, agent.reader),
        *request.attachments,
    ]
    events = run_chat_turn(
        thread_id=str(thread.id),
        user_id=str(current_user.id),
        model=resolve_chat_model(request.model, agent.default_model),
        api_key=get_user_decrypted_api_key(current_user),
        text=request.message,
        attachments=attachments,
        message_id=request.message_id,
        build_agent=agent.builder(thread.project_id),
        build_input=agent.build_input,
        run_config=agent.run_config,
    )
    try:
        turn = await start_turn(thread.id, events)
    except TurnAlreadyRunning as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=STILL_ANSWERING
        ) from error
    return StreamingResponse(
        sse_stream(turn.events(), timeout_event=detached_event()),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


async def _first_turn_document(
    thread: ChatThread, reader: ThreadReader
) -> list[ChatAttachment]:
    """The project's document, for a thread kept in a project that has said nothing
    yet: the page uploads the report to the project, not with the message. 409 while
    the document is still being read."""

    if thread.project_id is None or await load_thread_messages(
        str(thread.id), reader=reader
    ):
        return []
    try:
        return [await project_document(thread.project_id)]
    except DocumentNotReady as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT
            if error.state == "reading"
            else status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=NOT_READY[error.state],
        ) from error


@router.post("/threads/{thread_id}/cancel", status_code=status.HTTP_204_NO_CONTENT)
async def cancel_chat_turn(
    thread_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
) -> Response:
    """Ask the thread's running turn to stop, whichever worker runs it.

    The turn notices within a few seconds. Asking when nothing runs does nothing.
    """

    await chat_thread_service.get_thread(thread_id=thread_id, user=current_user)
    await turn_claims.request_cancel(thread_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Catalogues, titles, attachments -------------------------------------------


@router.get("/models", response_model=list[ChatModelResponse])
async def list_chat_models(
    _current_user: User = Depends(get_current_user),
) -> list[ChatModelResponse]:
    """The models /chat's picker offers, with its default."""

    return [
        ChatModelResponse(
            id=option.id,
            name=option.name,
            is_default=option.model == DEFAULT_CHAT_MODEL,
        )
        for option in CHAT_MODELS
    ]


@router.get("/skills", response_model=list[ChatSkillResponse])
async def list_chat_skills(
    _current_user: User = Depends(get_current_user),
) -> list[ChatSkillResponse]:
    return [
        ChatSkillResponse(name=skill.name, description=skill.description)
        for skill in chat_skill_catalogue()
    ]


@router.post("/threads/{thread_id}/title", response_model=ChatThreadResponse)
async def generate_thread_title(
    thread_id: uuid.UUID,
    request: GenerateTitleRequest,
    current_user: User = Depends(get_current_user),
) -> ChatThread:
    """Generate a title from the opening messages and store it on the thread.

    Idempotent: a thread that already has a title keeps it. assistant-ui asks
    for a title around the end of a thread's first run, sometimes more than once.
    """

    thread = await chat_thread_service.get_thread(
        thread_id=thread_id, user=current_user
    )
    if thread.title:
        return thread
    title = await generate_title(
        request.messages, get_user_decrypted_api_key(current_user)
    )
    return await chat_thread_service.rename_thread(
        thread_id=thread_id, user=current_user, title=title
    )


# The largest main document the project upload form accepts
# (frontend/components/analysis-form/upload-section.tsx), so any draft a user can
# review in a project can also be attached in the chat.
MAX_ATTACHMENT_BYTES = 80 * 1024 * 1024


async def _read_attachment(file: UploadFile) -> bytes:
    """The upload's bytes, refusing one past ``MAX_ATTACHMENT_BYTES`` with a 413.

    Starlette has already spooled the upload to disk with no cap of its own, so
    this bounds what is read into memory and converted, not what was sent.
    """

    data = await file.read(MAX_ATTACHMENT_BYTES + 1)
    if len(data) > MAX_ATTACHMENT_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"The document exceeds {MAX_ATTACHMENT_BYTES // (1024 * 1024)} MB.",
        )
    return data


@router.post("/extract", response_model=ExtractResponse)
async def extract_attachment_text(
    file: UploadFile,
    _current_user: User = Depends(get_current_user),
) -> ExtractResponse:
    """Markdown text of an attached PDF or DOCX, for the message that sends it."""

    try:
        text = await extract_markdown(file.filename or "", await _read_attachment(file))
    except UnsupportedDocumentError as error:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail=str(error)
        ) from error
    except (EmptyDocumentError, UnreadableDocumentError) as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(error)
        ) from error
    except ArchiveTooLargeError as error:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE, detail=str(error)
        ) from error
    return ExtractResponse(text=text)
