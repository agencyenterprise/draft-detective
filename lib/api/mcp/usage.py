"""Records each MCP tool call, for the admin dashboard's usage per user."""

import logging

import mcp_types as mt
from fastmcp.server.dependencies import get_access_token
from fastmcp.server.middleware import CallNext, Middleware, MiddlewareContext
from fastmcp.tools.base import ToolResult

from lib.api.mcp import helpers
from lib.config.database import get_async_db_session
from lib.models.mcp_tool_call import MCPToolCall

logger = logging.getLogger(__name__)


async def _record_call(tool_name: str) -> None:
    """Store the call. Best-effort: a call never fails because it wasn't counted."""
    try:
        token = get_access_token()
        if token is None:
            return
        user = await helpers.resolve_user(token)
        async with get_async_db_session() as session:
            session.add(MCPToolCall(user_id=user.id, tool_name=tool_name))
            await session.commit()
    except Exception:  # noqa: BLE001 - counting is optional; the call is not
        logger.warning("could not record an MCP call to %s", tool_name, exc_info=True)


class ToolCallRecorder(Middleware):
    """Counts a call when it arrives, so one that fails or is cut short counts too."""

    async def on_call_tool(
        self,
        context: MiddlewareContext[mt.CallToolRequestParams],
        call_next: CallNext[mt.CallToolRequestParams, ToolResult],
    ) -> ToolResult:
        await _record_call(context.message.name)
        return await call_next(context)
