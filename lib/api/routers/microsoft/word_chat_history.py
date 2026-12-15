"""The Word add-in chat's earlier conversations about the open document.

The pane lists them (the current one and those set aside by New chat) and can make any
of them current again (``lib/services/microsoft/word/chat_history.py``). Sending,
resuming and reading the current conversation stay in ``word_chat.py``, under the same
``/chat`` prefix.
"""

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field

from lib.api.addin_auth import AddinIdentity, get_addin_identity
from lib.api.routers.microsoft.word_chat import URL_DESCRIPTION
from lib.services.microsoft.word import chat_history
from lib.services.microsoft.word.handoffs import Account

# Mounted under the /word router (``word.py``), which every add-in route shares.
router = APIRouter(prefix="/chat", tags=["microsoft", "word"])


def _account(caller: AddinIdentity) -> Account:
    return Account(oid=caller.oid, tid=caller.tid)


class WordChatThreadSummary(BaseModel):
    id: UUID
    title: str | None = Field(
        description=(
            "Its first message, shortened; None for a conversation started before "
            "titles were kept"
        )
    )
    created_at: datetime
    last_turn_at: datetime = Field(description="When its last message was sent")
    current: bool = Field(
        description="The one the pane shows, which the next message goes to"
    )


class WordChatOpenRequest(BaseModel):
    url: str = Field(description=URL_DESCRIPTION)
    thread_id: UUID = Field(description="One of GET /threads for the same document")


@router.get("/threads", response_model=list[WordChatThreadSummary])
async def list_threads(
    url: str = Query(description=URL_DESCRIPTION),
    caller: AddinIdentity = Depends(get_addin_identity),
) -> list[WordChatThreadSummary]:
    """The caller's conversations about this document, the latest first: the current
    one, and those set aside by New chat or by reopening another."""

    threads = await chat_history.for_document(_account(caller), url)
    current = next((t.id for t in threads if t.cleared_at is None), None)
    return [
        WordChatThreadSummary(
            id=thread.id,
            title=thread.title,
            created_at=thread.created_at,
            last_turn_at=thread.last_turn_at,
            current=thread.id == current,
        )
        for thread in threads
    ]


@router.post("/thread/open", status_code=status.HTTP_204_NO_CONTENT)
async def open_thread(
    request: WordChatOpenRequest,
    caller: AddinIdentity = Depends(get_addin_identity),
) -> Response:
    """Make an earlier conversation about this document the current one again.

    The pane then reads it back with GET /thread, and the next message carries it on.
    The conversation current until now is set aside, still listed. 404 when the caller
    has no such conversation about this document.
    """

    if not await chat_history.reopen(_account(caller), request.url, request.thread_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No conversation with that id about this document",
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
