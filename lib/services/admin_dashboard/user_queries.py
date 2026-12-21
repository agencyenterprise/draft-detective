"""Who used Draft Detective in the window, and through what.

Each source keeps its use in its own table, so each is counted per user on its own
and the counts are joined to `users` afterwards: a person who only used the Word
add-in has no project, and one who only read through MCP has no run, yet both are
listed. Word chats of a Microsoft account that is linked to no user
(`lib/services/microsoft/linked_users.py`) have nobody to be listed under.
"""

import uuid
from collections.abc import Collection

from sqlalchemy import Subquery, distinct, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import col

from lib.models.conversation import Conversation
from lib.models.mcp_tool_call import MCPToolCall
from lib.models.microsoft_word_chat_thread import MicrosoftWordChatThread
from lib.models.project import Project
from lib.models.user import User, UserRole
from lib.models.workflow_run import WorkflowRun
from lib.services.admin_dashboard.models import ActiveUserItem
from lib.services.admin_dashboard.queries import (
    _in_current,
    _is_assessment,
    _user_not_ignored,
)
from lib.services.admin_dashboard.window import DashboardWindow


def _assessments_by_user(window: DashboardWindow) -> Subquery:
    created_at = col(WorkflowRun.created_at)
    return (
        select(
            col(Project.user_id).label("user_id"),
            func.count().label("runs"),
            func.count(distinct(col(Project.id))).label("projects"),
            func.max(created_at).label("last_at"),
        )
        .select_from(WorkflowRun)
        .join(Project, col(WorkflowRun.project_id) == col(Project.id))
        .where(_in_current(window, created_at), _is_assessment())
        .group_by(col(Project.user_id))
        .subquery("assessments")
    )


def _word_conversations_by_user(window: DashboardWindow) -> Subquery:
    """Conversations with a message in the window, whenever they were started.

    The window ends now, so a conversation's latest message is in it exactly when
    any of its messages is.
    """
    last_turn_at = col(MicrosoftWordChatThread.last_turn_at)
    return (
        select(
            col(Conversation.user_id).label("user_id"),
            func.count().label("conversations"),
            func.max(last_turn_at).label("last_at"),
        )
        .select_from(MicrosoftWordChatThread)
        .join(Conversation, col(Conversation.id) == col(MicrosoftWordChatThread.id))
        .where(_in_current(window, last_turn_at))
        .group_by(col(Conversation.user_id))
        .subquery("word")
    )


def _mcp_calls_by_user(window: DashboardWindow) -> Subquery:
    created_at = col(MCPToolCall.created_at)
    return (
        select(
            col(MCPToolCall.user_id).label("user_id"),
            func.count().label("calls"),
            func.max(created_at).label("last_at"),
        )
        .where(_in_current(window, created_at))
        .group_by(col(MCPToolCall.user_id))
        .subquery("mcp")
    )


async def get_top_users(
    session: AsyncSession,
    window: DashboardWindow,
    limit: int,
    ignored_user_ids: Collection[uuid.UUID] = (),
) -> list[ActiveUserItem]:
    """Users active through any source: by assessments, then Word, then MCP."""
    assessments = _assessments_by_user(window)
    word = _word_conversations_by_user(window)
    mcp = _mcp_calls_by_user(window)

    runs = func.coalesce(assessments.c.runs, 0)
    conversations = func.coalesce(word.c.conversations, 0)
    calls = func.coalesce(mcp.c.calls, 0)
    # Postgres' greatest() skips NULLs, so an unused source doesn't blank it.
    last_active_at = func.greatest(assessments.c.last_at, word.c.last_at, mcp.c.last_at)

    user_id = col(User.id)
    stmt = (
        select(
            user_id,
            col(User.name),
            col(User.email),
            col(User.role),
            runs,
            func.coalesce(assessments.c.projects, 0),
            conversations,
            calls,
            last_active_at,
        )
        .select_from(User)
        .outerjoin(assessments, assessments.c.user_id == user_id)
        .outerjoin(word, word.c.user_id == user_id)
        .outerjoin(mcp, mcp.c.user_id == user_id)
        .where(
            or_(
                assessments.c.user_id.is_not(None),
                word.c.user_id.is_not(None),
                mcp.c.user_id.is_not(None),
            ),
            _user_not_ignored(user_id, ignored_user_ids),
        )
        .order_by(
            runs.desc(), conversations.desc(), calls.desc(), last_active_at.desc()
        )
        .limit(limit)
    )

    return [
        ActiveUserItem(
            user_id=row[0],
            name=row[1],
            email=row[2],
            role=UserRole(row[3]),
            workflow_runs=row[4],
            projects=row[5],
            word_conversations=row[6],
            mcp_calls=row[7],
            last_active_at=row[8],
        )
        for row in (await session.execute(stmt)).all()
    ]
