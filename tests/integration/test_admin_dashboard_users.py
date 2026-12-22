"""Integration tests for the dashboard's Users tab: who used what.

The people here never ran an assessment, which is what used to keep them off the
list. Every assertion is on the fixtures' own users, so parallel tests can't move it.
"""

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import pytest
import pytest_asyncio
from fastmcp import FastMCP
from fastmcp.client import Client
from fastmcp.exceptions import ToolError
from fastmcp.server.auth import AccessToken
from mcp.server.auth.middleware.auth_context import auth_context_var
from mcp.server.auth.middleware.bearer_auth import AuthenticatedUser
from sqlalchemy import Text, cast, delete, select, text
from sqlmodel import col

from lib.api.mcp.usage import ToolCallRecorder
from lib.config.database import get_async_db_session
from lib.models.conversation import Conversation, ConversationKind
from lib.models.mcp_tool_call import MCPToolCall
from lib.models.user import User, UserRole
from lib.services.admin_dashboard import user_queries
from lib.services.admin_dashboard.models import ActiveUserItem
from lib.services.admin_dashboard.window import DashboardWindow
from tests.integration.checkpoints import add_checkpoint, create_checkpoint_tables

NOW = datetime.now(UTC)
DAYS = 7
BEFORE_WINDOW = NOW - timedelta(days=DAYS + 1)


def _user(label: str) -> User:
    return User(
        id=uuid.uuid4(),
        email=f"dash-users-{label}-{uuid.uuid4()}@example.com",
        name=label,
        role=UserRole.USER,
        show_experimental_features=False,
    )


@pytest_asyncio.fixture
async def user() -> AsyncIterator[User]:
    await create_checkpoint_tables()
    person = _user("someone")
    async with get_async_db_session() as session:
        session.add(person)
        await session.commit()

    yield person

    async with get_async_db_session() as session:
        threads = await session.scalars(
            select(cast(col(Conversation.id), Text)).where(
                col(Conversation.user_id) == person.id
            )
        )
        await session.execute(
            text("DELETE FROM checkpoints WHERE thread_id = ANY(:threads)"),
            {"threads": list(threads)},
        )
        await session.execute(
            delete(Conversation).where(col(Conversation.user_id) == person.id)
        )
        await session.execute(delete(User).where(col(User.id) == person.id))
        await session.commit()


async def _add_word_conversation(user: User, *messages: datetime) -> None:
    """A Word conversation with a message at each of these times, if any."""
    conversation = Conversation(
        id=uuid.uuid4(),
        kind=ConversationKind.WORD,
        user_id=user.id,
        created_at=min(messages, default=NOW),
    )
    async with get_async_db_session() as session:
        session.add(conversation)
        for sent_at in messages:
            await add_checkpoint(session, str(conversation.id), sent_at)
        await session.commit()


async def _add_mcp_call(user: User, at: datetime) -> None:
    async with get_async_db_session() as session:
        session.add(
            MCPToolCall(user_id=user.id, tool_name="list_projects", created_at=at)
        )
        await session.commit()


async def _listed(user: User, ignored: list[uuid.UUID]) -> ActiveUserItem | None:
    async with get_async_db_session() as session:
        rows = await user_queries.get_top_users(
            session, DashboardWindow.for_days(DAYS), ignored
        )
    return next((row for row in rows if row.user_id == user.id), None)


@pytest.mark.asyncio
async def test_a_word_only_user_is_listed_with_their_conversations(user: User) -> None:
    hour_ago = NOW - timedelta(hours=1)
    await _add_word_conversation(user, hour_ago, hour_ago)
    # Started earlier and continued in the window: used in it.
    await _add_word_conversation(user, BEFORE_WINDOW, NOW - timedelta(hours=2))
    await _add_word_conversation(user, BEFORE_WINDOW)

    row = await _listed(user, [])

    assert row is not None
    assert (row.workflow_runs, row.projects) == (0, 0)
    assert row.word_conversations == 2
    assert row.mcp_calls == 0
    assert row.last_active_at == hour_ago
    assert await _listed(user, [user.id]) is None


@pytest.mark.asyncio
async def test_sources_are_counted_apart_and_the_latest_use_wins(user: User) -> None:
    await _add_word_conversation(user, NOW - timedelta(hours=3))
    await _add_mcp_call(user, NOW - timedelta(hours=2))
    await _add_mcp_call(user, NOW - timedelta(hours=1))
    await _add_mcp_call(user, BEFORE_WINDOW)

    row = await _listed(user, [])

    assert row is not None
    assert (row.word_conversations, row.mcp_calls) == (1, 2)
    assert row.last_active_at == NOW - timedelta(hours=1)


@pytest.mark.asyncio
async def test_use_before_the_window_lists_nobody(user: User) -> None:
    await _add_word_conversation(user, BEFORE_WINDOW)
    await _add_mcp_call(user, BEFORE_WINDOW)

    assert await _listed(user, []) is None


@pytest.mark.asyncio
async def test_a_conversation_nobody_wrote_in_is_not_use(user: User) -> None:
    await _add_word_conversation(user)

    assert await _listed(user, []) is None


@pytest.mark.asyncio
async def test_a_message_after_the_window_does_not_hide_the_ones_in_it(
    user: User,
) -> None:
    """One sent while the dashboard is being computed lands past the window's end."""
    hour_ago = NOW - timedelta(hours=1)
    await _add_word_conversation(user, hour_ago, NOW + timedelta(hours=1))

    row = await _listed(user, [])

    assert row is not None
    assert (row.word_conversations, row.last_active_at) == (1, hour_ago)


@pytest.mark.asyncio
async def test_users_are_listed_without_langgraphs_tables() -> None:
    """As in the chat figures' test: seen through a search path that has none."""
    async with get_async_db_session() as session:
        for name in (
            "users",
            "projects",
            "workflow_runs",
            "conversations",
            "mcp_tool_calls",
        ):
            await session.execute(
                text(f"CREATE TEMP TABLE {name} (LIKE public.{name})")
            )
        person = _user("mcp-only")
        await session.execute(text("SET LOCAL search_path = pg_temp, pg_catalog"))
        session.add(person)
        await session.flush()
        session.add(MCPToolCall(user_id=person.id, tool_name="list_projects"))
        await session.flush()

        rows = await user_queries.get_top_users(session, DashboardWindow.for_days(DAYS))
        await session.rollback()

    assert [(row.word_conversations, row.mcp_calls) for row in rows] == [(0, 1)]


@pytest.mark.asyncio
async def test_the_recorder_stores_calls_under_the_signed_in_user(user: User) -> None:
    server = FastMCP("test", middleware=[ToolCallRecorder()])

    @server.tool
    def works() -> str:
        return "ok"

    @server.tool
    def fails() -> str:
        raise ValueError("no")

    token = AccessToken(
        token="t", client_id="c", scopes=[], claims={"email": user.email}
    )
    reset = auth_context_var.set(AuthenticatedUser(token))
    try:
        async with Client(transport=server) as client:
            await client.call_tool("works", {})
            with pytest.raises(ToolError):
                await client.call_tool("fails", {})
            # Reaches no tool, so it is not stored: the client chose the text.
            with pytest.raises(ToolError):
                await client.call_tool("no_such_tool", {})
    finally:
        auth_context_var.reset(reset)

    async with get_async_db_session() as session:
        names = await session.scalars(
            select(col(MCPToolCall.tool_name)).where(
                col(MCPToolCall.user_id) == user.id
            )
        )
        assert sorted(names) == ["fails", "works"]
