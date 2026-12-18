"""Live reports, which are projects, on the real Postgres: the project list leaves
them out, a new project doesn't take its grouping from one, a project holds several
conversations and deleting it deletes them, opening a live report reuses its
conversation, and the live report list orders by latest activity.
"""

import asyncio
import uuid
from unittest.mock import AsyncMock, patch

import pytest
import pytest_asyncio
from sqlalchemy import delete
from sqlmodel import col

from lib.config.database import get_async_db_session
from lib.models.chat_thread import ChatThread, ChatThreadKind
from lib.models.conversation import Conversation
from lib.models.project import Project, ProjectKind
from lib.models.user import User
from lib.services import chat_thread_service, live_reports
from lib.services.chat_thread_service import ThreadCursor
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
async def test_deleting_the_project_deletes_every_conversation_in_it(user):
    project = await projects.create_project(
        "Live report", user, kind=ProjectKind.LIVE_REPORT
    )
    report = await live_reports.open_conversation(project, user)
    other = await chat_thread_service.create_thread(
        user, kind=ChatThreadKind.CHAT, project_id=project.id
    )

    with patch.object(projects, "delete_thread_state", AsyncMock()) as state:
        await projects.delete_project(str(project.id), user)

    async with get_async_db_session() as session:
        for thread in (report, other):
            assert await session.get(ChatThread, thread.id) is None
            assert await session.get(Conversation, thread.id) is None
        assert await session.get(Project, project.id) is None
    assert {c.args[0] for c in state.await_args_list} == {str(report.id), str(other.id)}


@pytest.mark.asyncio
async def test_opening_a_live_report_reuses_its_latest_conversation(user):
    project = await projects.create_project(
        "Live report", user, kind=ProjectKind.LIVE_REPORT
    )

    first = await live_reports.open_conversation(project, user)
    again = await live_reports.open_conversation(project, user)

    assert again.id == first.id
    assert first.project_id == project.id
    assert first.kind == ChatThreadKind.LIVE_REPORT
    assert first.title == "Live report"


@pytest.mark.asyncio
async def test_two_first_opens_at_once_get_the_same_conversation(user):
    project = await projects.create_project(
        "Live report", user, kind=ProjectKind.LIVE_REPORT
    )
    check = live_reports._latest

    async def slow_check(session, project_id):
        # Every open looks before any of them creates: the race the lock prevents.
        found = await check(session, project_id)
        await asyncio.sleep(0.2)
        return found

    with patch.object(live_reports, "_latest", slow_check):
        opened = await asyncio.gather(
            *(live_reports.open_conversation(project, user) for _ in range(4))
        )

    assert {thread.id for thread in opened} == {opened[0].id}


@pytest.mark.asyncio
async def test_the_list_shows_live_reports_by_their_latest_activity(user):
    never_opened = await projects.create_project(
        "Never opened", user, kind=ProjectKind.LIVE_REPORT
    )
    talked = await projects.create_project(
        "Talked about", user, kind=ProjectKind.LIVE_REPORT
    )
    await projects.create_project("A review", user)
    conversation = await live_reports.open_conversation(talked, user)
    await chat_thread_service.touch_thread(thread_id=conversation.id, user=user)

    listed = await live_reports.list_live_reports(user)

    assert [r.id for r in listed] == [talked.id, never_opened.id]
    assert listed[1].last_updated_at == never_opened.last_updated_at
    assert not any(r.is_running for r in listed)
    found = await live_reports.list_live_reports(user, search="never")
    assert [r.id for r in found] == [never_opened.id]
    page = await live_reports.list_live_reports(
        user,
        limit=1,
        after=ThreadCursor(last_updated_at=listed[0].last_updated_at, id=listed[0].id),
    )
    assert [r.id for r in page] == [never_opened.id]
