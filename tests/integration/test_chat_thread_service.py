"""Integration tests for chat_thread_service.

Hits the real Postgres used by the rest of the test suite (same DATABASE_URL),
so the UUID columns behave as they do in production. Verifies per-user scoping
(cross-user access 404s) and thread CRUD. The conversation itself is not in this
table any more: it lives in the LangGraph checkpointer, keyed by the thread id.
"""

import uuid

import pytest
import pytest_asyncio
from fastapi import HTTPException
from sqlalchemy import delete
from sqlmodel import col

from lib.config.database import get_async_db_session
from lib.models.chat_thread import ChatThread, ChatThreadKind
from lib.models.conversation import Conversation, ConversationKind
from lib.models.project import Project, ProjectKind
from lib.models.user import User
from lib.services import chat_thread_service as svc
from lib.services.projects.service import create_project


async def _create_user() -> User:
    async with get_async_db_session() as session:
        user = User(
            email=f"chat-test-{uuid.uuid4().hex[:12]}@example.com",
            name="Chat Test User",
        )
        session.add(user)
        await session.commit()
        await session.refresh(user)
        return user


async def _delete_user(user_id: uuid.UUID) -> None:
    # Each thread's conversation row goes first, which takes the thread with it: the
    # user's going would only unlink the conversation (ON DELETE SET NULL).
    async with get_async_db_session() as session:
        await session.execute(
            delete(Conversation).where(col(Conversation.user_id) == user_id)
        )
        # Live reports' projects only unlink from a deleted user: delete them too.
        await session.execute(delete(Project).where(col(Project.user_id) == user_id))
        await session.execute(delete(User).where(col(User.id) == user_id))
        await session.commit()


async def _live_report(user: User, title: str) -> ChatThread:
    """A live report, which always keeps its document in a project."""

    project = await create_project(title, user, kind=ProjectKind.LIVE_REPORT)
    return await svc.create_thread(
        user, title=title, kind=ChatThreadKind.LIVE_REPORT, project_id=project.id
    )


@pytest_asyncio.fixture
async def user():
    created = await _create_user()
    yield created
    await _delete_user(created.id)


@pytest_asyncio.fixture
async def other_user():
    created = await _create_user()
    yield created
    await _delete_user(created.id)


@pytest.mark.asyncio
async def test_list_threads_scoped_to_owner(user, other_user):
    mine_a = await svc.create_thread(user, title="A")
    mine_b = await svc.create_thread(user, title="B")
    await svc.create_thread(other_user, title="theirs")

    threads = await svc.list_threads(user)

    assert {t.id for t in threads} == {mine_a.id, mine_b.id}


@pytest.mark.asyncio
async def test_each_kind_is_listed_apart(user):
    chat = await svc.create_thread(user, title="chat")
    report = await _live_report(user, "report")

    chats = await svc.list_threads(user)
    reports = await svc.list_threads(user, kind=ChatThreadKind.LIVE_REPORT)

    assert [t.id for t in chats] == [chat.id]
    assert [t.id for t in reports] == [report.id]
    assert reports[0].kind == ChatThreadKind.LIVE_REPORT


@pytest.mark.asyncio
async def test_search_matches_every_word_of_the_title(user):
    report = ChatThreadKind.LIVE_REPORT
    cern = await _live_report(user, "CERN for AI revision")
    await _live_report(user, "USAF Readiness")
    percent = await _live_report(user, "Uplift of 50% in labs")

    async def found(search: str) -> list[uuid.UUID]:
        threads = await svc.list_threads(user, kind=report, search=search)
        return [t.id for t in threads]

    assert await found("ai cern") == [cern.id]
    assert await found("cern usaf") == []
    # A % or _ typed is matched as itself, not as a wildcard.
    assert await found("50%") == [percent.id]
    assert await found("_") == []


def _after(thread) -> svc.ThreadCursor:
    return svc.ThreadCursor(last_updated_at=thread.last_updated_at, id=thread.id)


@pytest.mark.asyncio
async def test_pages_list_every_thread_once_newest_first(user):
    created = [await svc.create_thread(user, title=f"report {i}") for i in range(5)]

    pages = [await svc.list_threads(user, limit=2)]
    while len(pages[-1]) == 2:
        pages.append(await svc.list_threads(user, limit=2, after=_after(pages[-1][-1])))

    assert [len(page) for page in pages] == [2, 2, 1]
    listed = [t.id for page in pages for t in page]
    assert listed == [t.id for t in await svc.list_threads(user)]
    assert set(listed) == {t.id for t in created}


@pytest.mark.asyncio
async def test_a_thread_moving_to_the_top_between_pages_shifts_nothing(user):
    for i in range(4):
        await svc.create_thread(user, title=f"report {i}")
    first = await svc.list_threads(user, limit=2)
    below = (await svc.list_threads(user))[2:]

    # A thread not yet listed gets a new turn and moves to the top.
    await svc.touch_thread(below[-1].id, user)
    second = await svc.list_threads(user, limit=2, after=_after(first[-1]))

    assert [t.id for t in second] == [below[0].id]
    assert not {t.id for t in first} & {t.id for t in second}


@pytest.mark.asyncio
async def test_get_thread_cross_user_raises_404(user, other_user):
    thread = await svc.create_thread(user, title="mine")

    assert (await svc.get_thread(thread.id, user)).id == thread.id

    with pytest.raises(HTTPException) as exc:
        await svc.get_thread(thread.id, other_user)
    assert exc.value.status_code == 404


@pytest.mark.asyncio
async def test_get_missing_thread_raises_404(user):
    with pytest.raises(HTTPException) as exc:
        await svc.get_thread(uuid.uuid4(), user)
    assert exc.value.status_code == 404


@pytest.mark.asyncio
async def test_rename_and_archive_persist(user):
    thread = await svc.create_thread(user)

    renamed = await svc.rename_thread(thread.id, user, "New Title")
    assert renamed.title == "New Title"

    archived = await svc.set_archived(thread.id, user, True)
    assert archived.is_archived is True

    reloaded = await svc.get_thread(thread.id, user)
    assert reloaded.title == "New Title"
    assert reloaded.is_archived is True


@pytest.mark.asyncio
async def test_rename_cross_user_raises_404(user, other_user):
    thread = await svc.create_thread(user, title="mine")

    with pytest.raises(HTTPException) as exc:
        await svc.rename_thread(thread.id, other_user, "hijacked")
    assert exc.value.status_code == 404

    assert (await svc.get_thread(thread.id, user)).title == "mine"


@pytest.mark.asyncio
async def test_delete_thread_removes_it(user):
    thread = await svc.create_thread(user)
    async with get_async_db_session() as session:
        shared = await session.get(Conversation, thread.id)
    assert shared is not None and shared.kind == ConversationKind.WEB
    assert shared.user_id == user.id

    await svc.delete_thread(thread.id, user)

    with pytest.raises(HTTPException) as exc:
        await svc.get_thread(thread.id, user)
    assert exc.value.status_code == 404
    # The shared row goes too, and with it anything the conversation owned.
    async with get_async_db_session() as session:
        assert await session.get(Conversation, thread.id) is None


@pytest.mark.asyncio
async def test_delete_thread_cross_user_raises_404(user, other_user):
    thread = await svc.create_thread(user)

    with pytest.raises(HTTPException) as exc:
        await svc.delete_thread(thread.id, other_user)
    assert exc.value.status_code == 404

    # Still present for the real owner.
    assert (await svc.get_thread(thread.id, user)).id == thread.id
