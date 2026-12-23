"""Make the router's trailing-slash redirects work behind a proxy."""

from starlette.datastructures import URL, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send


class RelativeSlashRedirectMiddleware:
    """Send the router's trailing-slash redirect as a path, not a full URL.

    Starlette builds the redirect from the request's scheme and Host header. Behind a
    proxy those can describe the last hop, not the address the client used: behind
    CloudFront and a load balancer on plain HTTP the client got
    `http://<host>:8000/api/projects`, which it can't reach. A client resolves a
    relative Location against the URL it requested, so no proxy has to be trusted.

    Only a 307 to the request's own origin changes. Redirects to other sites, such as
    the MCP sign-in's, stay absolute.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_wrapper(message: Message) -> None:
            if message["type"] == "http.response.start" and message["status"] == 307:
                _make_location_relative(MutableHeaders(scope=message), URL(scope=scope))
            await send(message)

        await self.app(scope, receive, send_wrapper)


def _make_location_relative(headers: MutableHeaders, request_url: URL) -> None:
    origin = f"{request_url.scheme}://{request_url.netloc}"
    location = headers.get("location", "")
    path = location.removeprefix(origin)
    # A path starting with `//` would send the client to another host
    if path != location and path.startswith("/") and not path.startswith("//"):
        headers["location"] = path
