"""A file download that cleans up after itself."""

from pathlib import Path

from fastapi.responses import FileResponse
from starlette.types import Receive, Scope, Send


class TempFileResponse(FileResponse):
    """A FileResponse that deletes its file once sent, even when the client disconnects mid-download.

    A background task wouldn't do: Starlette runs it only after a send that succeeds.
    """

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            Path(self.path).unlink(missing_ok=True)
