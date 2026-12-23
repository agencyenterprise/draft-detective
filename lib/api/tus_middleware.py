"""Adjustments to tuspyserver's TUS responses."""

from urllib.parse import urlsplit, urlunsplit

from fastapi import Request
from fastapi.responses import Response
from starlette.middleware.base import BaseHTTPMiddleware


class TusTerminationMiddleware(BaseHTTPMiddleware):
    """Handle TUS termination 404s gracefully - treat as already deleted."""

    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        # TUS DELETE on completed uploads returns 404 - treat as success
        if (
            request.method == "DELETE"
            and request.url.path.startswith("/tus/")
            and response.status_code == 404
        ):
            return Response(status_code=204)
        return response


class TusRelativeLocationMiddleware(BaseHTTPMiddleware):
    """Send a new upload's Location as a path, not a full URL.

    tuspyserver builds the URL from the request's Host and X-Forwarded-Proto. Behind
    more than one proxy those describe the last hop, not the address the client
    used: behind CloudFront and a load balancer on plain HTTP the client got
    `http://<host>:8000/tus/<id>`, which an HTTPS page may not call. The TUS protocol
    allows a relative Location, and clients resolve it against the URL they posted to.
    """

    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        location = response.headers.get("location")
        if request.url.path.startswith("/tus") and location:
            response.headers["location"] = _path_only(location)
        return response


def _path_only(url: str) -> str:
    parts = urlsplit(url)
    return urlunsplit(("", "", parts.path, parts.query, ""))
