"""The Word add-in chat's conversations about the open document, listed for the pane.

The pane shows any of them by naming it to ``GET /thread``; sending, resuming and
reading a conversation stay in ``word_chat.py``, under the same ``/chat`` prefix.
"""

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Query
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


@router.get("/threads", response_model=list[WordChatThreadSummary])
async def list_threads(
    url: str = Query(description=URL_DESCRIPTION),
    caller: AddinIdentity = Depends(get_addin_identity),
) -> list[WordChatThreadSummary]:
    """The caller's conversations about this document, the latest first."""

    threads = await chat_history.for_document(_account(caller), url)
    return [
        WordChatThreadSummary(
            id=thread.id,
            title=thread.title,
            created_at=thread.created_at,
            last_turn_at=thread.last_turn_at,
        )
        for thread in threads
    ]
