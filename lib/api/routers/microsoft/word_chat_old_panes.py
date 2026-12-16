"""OLD_PANES: what a Word pane loaded before the pane named its conversation still calls.

Its New chat posts here; the server keeps no current conversation to set aside any more,
so this only answers. Remove with the rest of OLD_PANES (``word_chat.py``) once every
pane has reloaded.
"""

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel

from lib.api.addin_auth import AddinIdentity, get_addin_identity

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
    _request: OldClearRequest,
    _caller: AddinIdentity = Depends(get_addin_identity),
) -> Response:
    """Nothing to set aside: an old pane's next message goes to the latest conversation."""

    return Response(status_code=status.HTTP_204_NO_CONTENT)
