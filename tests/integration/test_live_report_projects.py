"""Live reports' projects, on the real Postgres: the project list leaves them out,
a new project doesn't take its grouping from one, every live report has one, a
project holds several conversations, deleting it deletes them, and a live report's
project goes with the last of them.
"""

import uuid
from unittest.mock import AsyncMock, patch

import pytest
import pytest_asyncio
from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError
from sqlmodel import col

from lib.config.database import get_async_db_session
from lib.models.chat_thread import ChatThread, ChatThreadKind
from lib.models.conversation import Conversation
from lib.models.project import Project, ProjectKind
from lib.models.user import User
from lib.services import chat_thread_service
from lib.services.live_report_projects import release_project
from lib.services.projects import service as projects


@pytest_asyncio.fixture
async def user():
    async with get_async_db_session() as session:
        created = User(
            email=f"live-report-{uuid.uuid4().hex[:12]}@example.com",
            name="Live Report Test User",
        )
        session.add(created)
        await session.commit()
        await session.refresh(created)
    yield created
    # Projects only unlink from a deleted user, and a thread's conversation row
    # takes the thread with it: delete both explicitly.
    async with get_async_db_session() as session:
        await session.execute(
            delete(Conversation).where(col(Conversation.user_id) == created.id)
        )
        await session.execute(delete(Project).where(col(Project.user_id) == created.id))
        await session.execute(delete(User).where(col(User.id) == created.id))
        await session.commit()


@pytest.mark.asyncio
async def test_the_project_list_leaves_out_live_reports_projects(user):
    review = await projects.create_project("Review", user)
    report = await projects.create_project(
        "Live report", user, kind=ProjectKind.LIVE_REPORT
    )

    page = await projects.get_user_projects(user)

    assert [item.project.id for item in page.items] == [review.id]
    assert page.total == 1
    assert report.kind == ProjectKind.LIVE_REPORT
    assert review.kind == ProjectKind.REVIEW


@pytest.mark.asyncio
async def test_a_new_project_takes_its_grouping_from_the_last_review_project(user):
    await projects.create_project("Review", user, group_by_severity=False)
    # A live report's project, made later with the default grouping, doesn't count.
    await projects.create_project("Live report", user, kind=ProjectKind.LIVE_REPORT)

    created = await projects.create_project("Next review", user)

    assert created.group_by_severity is False


@pytest.mark.asyncio
async def test_deleting_the_project_deletes_its_live_report(user):
    project = await projects.create_project(
        "Live report", user, kind=ProjectKind.LIVE_REPORT
    )
    thread = await chat_thread_service.create_thread(
        user, kind=ChatThreadKind.LIVE_REPORT, project_id=project.id
    )

    with patch.object(projects, "delete_thread_state", AsyncMock()) as state:
        await projects.delete_project(str(project.id), user)

    async with get_async_db_session() as session:
        assert await session.get(ChatThread, thread.id) is None
        assert await session.get(Conversation, thread.id) is None
        assert await session.get(Project, project.id) is None
    state.assert_awaited_once_with(str(thread.id))


@pytest.mark.asyncio
async def test_a_live_report_needs_a_project(user):
    with pytest.raises(IntegrityError):
        await chat_thread_service.create_thread(user, kind=ChatThreadKind.LIVE_REPORT)


@pytest.mark.asyncio
async def test_a_project_holds_several_conversations(user):
    project = await projects.create_project(
        "Live report", user, kind=ProjectKind.LIVE_REPORT
    )
    first = await chat_thread_service.create_thread(
        user, kind=ChatThreadKind.LIVE_REPORT, project_id=project.id
    )
    second = await chat_thread_service.create_thread(
        user, kind=ChatThreadKind.LIVE_REPORT, project_id=project.id
    )
    chat = await chat_thread_service.create_thread(
        user, kind=ChatThreadKind.CHAT, project_id=project.id
    )

    assert {first.project_id, second.project_id, chat.project_id} == {project.id}


@pytest.mark.asyncio
async def test_a_live_reports_project_goes_with_the_last_conversation_in_it(user):
    project = await projects.create_project(
        "Live report", user, kind=ProjectKind.LIVE_REPORT
    )
    first, second = [
        await chat_thread_service.create_thread(
            user, kind=ChatThreadKind.LIVE_REPORT, project_id=project.id
        )
        for _ in range(2)
    ]

    await chat_thread_service.delete_thread(first.id, user)
    await release_project(project.id, user)
    async with get_async_db_session() as session:
        assert await session.get(Project, project.id) is not None

    await chat_thread_service.delete_thread(second.id, user)
    with patch.object(projects, "delete_thread_state", AsyncMock()):
        await release_project(project.id, user)
    async with get_async_db_session() as session:
        assert await session.get(Project, project.id) is None
