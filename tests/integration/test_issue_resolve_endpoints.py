"""Who may resolve an issue, and what resolving and unresolving store.

`POST /api/issues/{id}/resolve` and `/unresolve` take only an issue id, so the
endpoint itself looks up the project and asks for write access: only the owner
passes. An admin who may read the project (full_project sharing) and any other
user are refused, and the row stays as it was. An archived issue, from an
earlier revision, is handed back unchanged.
"""

import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import UTC, datetime

import pytest
import pytest_asyncio
from fastapi import HTTPException
from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlmodel import col

from lib.api.routers.issues import (
    IssueResponse,
    resolve_issue_endpoint,
    unresolve_issue_endpoint,
)
from lib.config.database import get_async_db_session
from lib.models.issue import Issue, IssueStatus
from lib.models.project import FeedbackVisibility, Project
from lib.models.user import User, UserRole
from lib.models.workflow_run import WorkflowRun, WorkflowRunStatus
from lib.workflows.models import SeverityEnum, WorkflowRunType

WORKFLOW_TYPE = WorkflowRunType.RECOMMENDATION_CHECK


def _user(role: UserRole) -> User:
    return User(
        id=uuid.uuid4(),
        email=f"issue-resolve-{uuid.uuid4()}@example.com",
        name="Test User",
        role=role,
        show_experimental_features=False,
    )


def _issue(project: Project, run: WorkflowRun, status: IssueStatus) -> Issue:
    return Issue(
        id=uuid.uuid4(),
        project_id=project.id,
        workflow_run_id=run.id,
        issue_hash=str(uuid.uuid4()),
        title="Unsupported recommendation",
        description="The recommendation has no finding behind it.",
        severity=SeverityEnum.HIGH,
        workflow_type=WORKFLOW_TYPE,
        status=status,
    )


class Setup(BaseModel):
    owner: User
    admin: User
    stranger: User
    active: Issue
    archived: Issue

    def non_owner(self, who: str) -> User:
        return {"admin": self.admin, "stranger": self.stranger}[who]


Endpoint = Callable[..., Awaitable[IssueResponse]]


@pytest_asyncio.fixture
async def setup() -> AsyncIterator[Setup]:
    owner, admin, stranger = (
        _user(UserRole.USER),
        _user(UserRole.ADMIN),
        _user(UserRole.USER),
    )
    project = Project(
        id=uuid.uuid4(),
        user_id=owner.id,
        title="issue resolve test",
        # Lets the admin read the project, which is not enough to resolve.
        feedback_visibility=FeedbackVisibility.FULL_PROJECT,
    )
    run = WorkflowRun(
        id=uuid.uuid4(),
        project_id=project.id,
        type=WORKFLOW_TYPE,
        langgraph_thread_id=str(uuid.uuid4()),
        status=WorkflowRunStatus.COMPLETED,
        revision=1,
    )
    active = _issue(project, run, IssueStatus.ACTIVE)
    archived = _issue(project, run, IssueStatus.ARCHIVED)
    users = [owner, admin, stranger]

    try:
        for rows in (users, [project], [run], [active, archived]):
            async with get_async_db_session() as session:
                session.add_all(rows)
                await session.commit()

        yield Setup(
            owner=owner,
            admin=admin,
            stranger=stranger,
            active=active,
            archived=archived,
        )
    finally:
        async with get_async_db_session() as session:
            await session.execute(
                delete(Issue).where(col(Issue.project_id) == project.id)
            )
            await session.execute(
                delete(WorkflowRun).where(col(WorkflowRun.id) == run.id)
            )
            await session.execute(delete(Project).where(col(Project.id) == project.id))
            await session.execute(
                delete(User).where(col(User.id).in_([u.id for u in users]))
            )
            await session.commit()


async def _stored(issue_id: uuid.UUID) -> Issue:
    async with get_async_db_session() as session:
        stmt = select(Issue).where(col(Issue.id) == issue_id)
        return (await session.execute(stmt)).scalar_one()


async def _mark_resolved(issue_id: uuid.UUID, by: uuid.UUID) -> None:
    async with get_async_db_session() as session:
        issue = (
            await session.execute(select(Issue).where(col(Issue.id) == issue_id))
        ).scalar_one()
        issue.resolved_by = by
        issue.resolved_at = datetime.now(UTC)
        await session.commit()


@pytest.mark.asyncio
async def test_the_owner_resolves_and_the_resolver_is_stored(setup: Setup) -> None:
    owner, issue = setup.owner, setup.active

    response = await resolve_issue_endpoint(issue.id, current_user=owner)

    assert response.id == issue.id
    assert response.resolved_by == owner.id
    assert response.resolved_at is not None
    stored = await _stored(issue.id)
    assert stored.resolved_by == owner.id
    assert stored.resolved_at is not None


@pytest.mark.asyncio
async def test_the_owner_unresolves_and_both_fields_clear(setup: Setup) -> None:
    owner, issue = setup.owner, setup.active
    await _mark_resolved(issue.id, by=owner.id)

    response = await unresolve_issue_endpoint(issue.id, current_user=owner)

    assert (response.resolved_by, response.resolved_at) == (None, None)
    stored = await _stored(issue.id)
    assert (stored.resolved_by, stored.resolved_at) == (None, None)


@pytest.mark.asyncio
@pytest.mark.parametrize("who", ["admin", "stranger"])
async def test_anyone_but_the_owner_cannot_resolve(setup: Setup, who: str) -> None:
    issue = setup.active

    with pytest.raises(HTTPException) as refused:
        await resolve_issue_endpoint(issue.id, current_user=setup.non_owner(who))

    assert refused.value.status_code == 403
    assert (await _stored(issue.id)).resolved_by is None


@pytest.mark.asyncio
@pytest.mark.parametrize("who", ["admin", "stranger"])
async def test_anyone_but_the_owner_cannot_unresolve(setup: Setup, who: str) -> None:
    owner, issue = setup.owner, setup.active
    await _mark_resolved(issue.id, by=owner.id)

    with pytest.raises(HTTPException) as refused:
        await unresolve_issue_endpoint(issue.id, current_user=setup.non_owner(who))

    assert refused.value.status_code == 403
    assert (await _stored(issue.id)).resolved_by == owner.id


@pytest.mark.asyncio
@pytest.mark.parametrize("endpoint", [resolve_issue_endpoint, unresolve_issue_endpoint])
async def test_an_unknown_issue_is_a_404(setup: Setup, endpoint: Endpoint) -> None:
    with pytest.raises(HTTPException) as missing:
        await endpoint(uuid.uuid4(), current_user=setup.owner)

    assert missing.value.status_code == 404


@pytest.mark.asyncio
async def test_an_archived_issue_is_returned_unchanged(setup: Setup) -> None:
    """Issues from an earlier revision are read-only: resolve stores nothing."""
    owner, issue = setup.owner, setup.archived

    response = await resolve_issue_endpoint(issue.id, current_user=owner)

    assert response.status == IssueStatus.ARCHIVED
    assert response.resolved_by is None
    assert (await _stored(issue.id)).resolved_by is None


@pytest.mark.asyncio
async def test_unresolving_an_archived_issue_keeps_its_resolution(setup: Setup) -> None:
    owner, issue = setup.owner, setup.archived
    await _mark_resolved(issue.id, by=owner.id)

    response = await unresolve_issue_endpoint(issue.id, current_user=owner)

    assert response.resolved_by == owner.id
    assert (await _stored(issue.id)).resolved_by == owner.id
