"""OLD_PANES: what a Word pane loaded before the pane named its conversation still calls.

Its New chat posts here, then sends its next message naming no conversation, which goes
to the latest one (``word_chat.py``). So New chat starts an empty conversation, which is
then the latest. Remove with the rest of OLD_PANES once every pane has reloaded.
"""

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel

from lib.api.addin_auth import AddinIdentity, get_addin_identity
from lib.api.routers.microsoft.word_chat import linked_user
from lib.services.microsoft.word import chat_threads
from lib.services.microsoft.word.handoffs import Account

# Mounted under the /word router (``word.py``), which every add-in route shares.
router = APIRouter(prefix="/chat", tags=["microsoft", "word"])


class OldClearRequest(BaseModel):
    url: str


@router.post(
    "/thread/clear",
    status_code=status.HTTP_204_NO_CONTENT,
    include_in_schema=False,
)
async def clear_thread(
    request: OldClearRequest,
    caller: AddinIdentity = Depends(get_addin_identity),
) -> Response:
    """Start an empty conversation, so the old pane's next message goes there."""

    account = Account(oid=caller.oid, tid=caller.tid)
    await chat_threads.start(account, request.url, await linked_user(caller))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
