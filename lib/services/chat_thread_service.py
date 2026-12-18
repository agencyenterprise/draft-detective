"""Business logic for the chat thread index.

Each thread belongs to a user; all reads and writes are scoped to the requesting
user, and cross-user access raises 404. The conversation itself is not here: it
is in the LangGraph checkpointer, keyed by the thread id (see
``lib/services/chat/history.py``).
"""

import uuid
from collections.abc import Sequence
from datetime import datetime

from fastapi import HTTPException
from pydantic import BaseModel
from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import col

from lib.config.database import get_async_db_session
from lib.models.chat_thread import ChatThread, ChatThreadKind
from lib.models.conversation import ConversationKind
from lib.models.user import User
from lib.services import conversations


class ThreadCursor(BaseModel):
    """Where a page of threads ends: the last thread's update time and id."""

    last_updated_at: datetime
    id: uuid.UUID


async def list_threads(
    user: User,
    kind: ChatThreadKind = ChatThreadKind.CHAT,
    *,
    search: str | None = None,
    limit: int | None = None,
    after: ThreadCursor | None = None,
) -> Sequence[ChatThread]:
    """The user's threads of one kind, most recently updated first: each page lists
    only its own.

    ``search`` keeps the threads whose title contains every word of it, in any
    order and ignoring case. ``limit`` caps the page; without it, every thread is
    returned. ``after`` starts the page after a thread already listed. Paging by
    position instead would repeat a thread or skip one whenever a thread further
    down gets a new turn and moves to the top between two pages.
    """

    stmt = (
        select(ChatThread)
        .where(col(ChatThread.user_id) == user.id)
        .where(col(ChatThread.kind) == kind)
        # The id breaks ties, so the order is total and a cursor is exact.
        .order_by(col(ChatThread.last_updated_at).desc(), col(ChatThread.id))
    )
    if after is not None:
        stmt = stmt.where(
            or_(
                col(ChatThread.last_updated_at) < after.last_updated_at,
                and_(
                    col(ChatThread.last_updated_at) == after.last_updated_at,
                    col(ChatThread.id) > after.id,
                ),
            )
        )
    for word in (search or "").split():
        stmt = stmt.where(
            col(ChatThread.title).ilike(f"%{escape_like(word)}%", escape="\\")
        )
    if limit is not None:
        stmt = stmt.limit(limit)
    async with get_async_db_session() as session:
        return list((await session.execute(stmt)).scalars().all())


def escape_like(text: str) -> str:
    """``text`` matched literally inside a LIKE pattern: its % and _ aren't wildcards."""

    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


async def create_thread(
    user: User,
    title: str | None = None,
    kind: ChatThreadKind = ChatThreadKind.CHAT,
    project_id: uuid.UUID | None = None,
) -> ChatThread:
    """A new thread. ``project_id`` is a live report's project, checked by the caller."""

    async with get_async_db_session() as session:
        thread = await add_thread(session, user, title, kind, project_id)
        await session.commit()
        await session.refresh(thread)
        return thread


async def add_thread(
    session: AsyncSession,
    user: User,
    title: str | None,
    kind: ChatThreadKind,
    project_id: uuid.UUID | None,
) -> ChatThread:
    """Adds a new thread to ``session``, for the caller to commit."""

    thread_id = await conversations.start(session, ConversationKind.WEB, user.id)
    thread = ChatThread(
        id=thread_id, user_id=user.id, title=title, kind=kind, project_id=project_id
    )
    session.add(thread)
    return thread


async def _get_owned_thread(
    session: AsyncSession, thread_id: uuid.UUID, user: User
) -> ChatThread:
    stmt = select(ChatThread).where(
        col(ChatThread.id) == thread_id, col(ChatThread.user_id) == user.id
    )
    thread = (await session.execute(stmt)).scalar_one_or_none()
    if thread is None:
        raise HTTPException(status_code=404, detail="Thread not found")
    return thread


async def get_thread(thread_id: uuid.UUID, user: User) -> ChatThread:
    async with get_async_db_session() as session:
        return await _get_owned_thread(session, thread_id, user)


async def rename_thread(thread_id: uuid.UUID, user: User, title: str) -> ChatThread:
    async with get_async_db_session() as session:
        thread = await _get_owned_thread(session, thread_id, user)
        thread.title = title
        session.add(thread)
        await session.commit()
        await session.refresh(thread)
        return thread


async def set_archived(
    thread_id: uuid.UUID, user: User, is_archived: bool
) -> ChatThread:
    async with get_async_db_session() as session:
        thread = await _get_owned_thread(session, thread_id, user)
        thread.is_archived = is_archived
        session.add(thread)
        await session.commit()
        await session.refresh(thread)
        return thread


async def touch_thread(thread_id: uuid.UUID, user: User) -> ChatThread:
    """Mark the thread as active now, so the list keeps recent threads on top."""

    async with get_async_db_session() as session:
        thread = await _get_owned_thread(session, thread_id, user)
        thread.last_updated_at = datetime.utcnow()
        session.add(thread)
        await session.commit()
        await session.refresh(thread)
        return thread


async def delete_thread(thread_id: uuid.UUID, user: User) -> None:
    async with get_async_db_session() as session:
        thread = await _get_owned_thread(session, thread_id, user)
        # The shared row; the thread's row here goes with it.
        await conversations.remove(session, thread.id)
        await session.commit()
