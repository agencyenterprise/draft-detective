"""Who used Draft Detective in the window, and through what.

Each source keeps its use in its own table, so each is counted per user on its own
and the counts are joined to `users` afterwards: a person who only used the Word
add-in has no project, and one who only read through MCP has no run, yet both are
listed. When they were last active is wider than the counts beside it: see
`_last_activity_by_user`. Word chats of a Microsoft account that is linked to no user
(`lib/services/microsoft/linked_users.py`) have nobody to be listed under.
"""

import uuid
from collections.abc import Collection

from sqlalchemy import Subquery, and_, distinct, func, not_, select, union_all
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement, Label
from sqlmodel import col

from lib.models.file import AUTO_DOWNLOADED_DESCRIPTION_PREFIX, UPLOADED_ROLES, File
from lib.models.mcp_tool_call import MCPToolCall
from lib.models.project import Project
from lib.models.user import User, UserRole
from lib.models.workflow_run import WorkflowRun
from lib.services.admin_dashboard.chat_queries import chats_by_user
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
        )
        .select_from(WorkflowRun)
        .join(Project, col(WorkflowRun.project_id) == col(Project.id))
        .where(_in_current(window, created_at), _is_assessment())
        .group_by(col(Project.user_id))
        .subquery("assessments")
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


def _is_upload() -> ColumnElement[bool]:
    """A file a person uploaded, not one the app extracted or downloaded.

    The role alone doesn't say: a downloaded reference is promoted to SUPPORT.
    """
    description = func.coalesce(col(File.description), "")
    return and_(
        col(File.role).in_(UPLOADED_ROLES),
        not_(description.startswith(AUTO_DOWNLOADED_DESCRIPTION_PREFIX)),
    )


def _last_activity_by_user(
    window: DashboardWindow, chats: Subquery, mcp: Subquery
) -> Subquery:
    """When each user last ran, created, uploaded, chatted or called through MCP.

    Wider than the assessments counted beside it: runs of every type, retired and
    internal ones included, so retiring a workflow doesn't move anyone's last
    activity back. Files the app fetched or extracted itself are not activity.
    """
    owner: Label[uuid.UUID | None] = col(Project.user_id).label("user_id")
    run_at = col(WorkflowRun.created_at)
    project_at = col(Project.created_at)
    file_at = col(File.created_at)
    events = union_all(
        select(owner, run_at.label("at"))
        .join(WorkflowRun, col(WorkflowRun.project_id) == col(Project.id))
        .where(_in_current(window, run_at)),
        select(owner, project_at.label("at")).where(_in_current(window, project_at)),
        select(owner, file_at.label("at"))
        .join(File, col(File.project_id) == col(Project.id))
        .where(_in_current(window, file_at), _is_upload()),
        select(chats.c.user_id, chats.c.last_at),
        select(mcp.c.user_id, mcp.c.last_at),
    ).subquery("events")
    return (
        select(events.c.user_id, func.max(events.c.at).label("last_at"))
        .group_by(events.c.user_id)
        .subquery("activity")
    )


async def get_top_users(
    session: AsyncSession,
    window: DashboardWindow,
    ignored_user_ids: Collection[uuid.UUID] = (),
) -> list[ActiveUserItem]:
    """Users with any activity in the window: by assessments, then Word, then MCP.

    All of them: assessments rank first, so any cut would drop exactly the people
    who only use the Word add-in or MCP.
    """
    assessments = _assessments_by_user(window)
    chats = await chats_by_user(session, window)
    mcp = _mcp_calls_by_user(window)
    activity = _last_activity_by_user(window, chats, mcp)

    runs = func.coalesce(assessments.c.runs, 0)
    conversations = func.coalesce(chats.c.word_conversations, 0)
    calls = func.coalesce(mcp.c.calls, 0)
    last_active_at = activity.c.last_at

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
        .join(activity, activity.c.user_id == user_id)
        .outerjoin(assessments, assessments.c.user_id == user_id)
        .outerjoin(chats, chats.c.user_id == user_id)
        .outerjoin(mcp, mcp.c.user_id == user_id)
        .where(_user_not_ignored(user_id, ignored_user_ids))
        .order_by(
            runs.desc(), conversations.desc(), calls.desc(), last_active_at.desc()
        )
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
