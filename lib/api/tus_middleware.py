"""Adjustments to tuspyserver's TUS responses."""

from urllib.parse import urlsplit, urlunsplit

from fastapi import Request
from fastapi.responses import Response
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.types import ASGIApp

_LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1"})


class TusTerminationMiddleware(BaseHTTPMiddleware):
    """Handle TUS termination 404s gracefully - treat as already deleted."""

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        response = await call_next(request)
        # TUS DELETE on completed uploads returns 404 - treat as success
        if (
            request.method == "DELETE"
            and request.url.path.startswith("/tus/")
            and response.status_code == 404
        ):
            return Response(status_code=204)
        return response


class TusPublicLocationMiddleware(BaseHTTPMiddleware):
    """Point a new upload's Location at the API's public address.

    tuspyserver builds the URL from the request's Host and X-Forwarded-Proto. Behind
    more than one proxy those describe the last hop, not the address the client
    used: behind CloudFront and a load balancer on plain HTTP the client got
    `http://<host>:8000/tus/<id>`, which an HTTPS page may not call. The public
    address comes from `tus_url` (the MCP server's, see `build_tus_url`). When that
    is a local address, as it is unless configured, tuspyserver's URL stays.
    """

    def __init__(self, app: ASGIApp, tus_url: str) -> None:
        super().__init__(app)
        parts = urlsplit(tus_url)
        local = parts.hostname in _LOCAL_HOSTS
        self._origin = None if local else (parts.scheme, parts.netloc)

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        response = await call_next(request)
        location = response.headers.get("location")
        if self._origin and request.url.path.startswith("/tus") and location:
            parts = urlsplit(location)
            response.headers["location"] = urlunsplit(
                (*self._origin, parts.path, parts.query, "")
            )
        return response
