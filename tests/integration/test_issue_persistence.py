"""How a finished run's issues replace the last run's, and how they are read back.

`persist_workflow_issues` sits at the end of every workflow: it archives the
active issues the previous run of the same workflow left on the same revision,
then writes the new ones, in one transaction. A wrong scope there wipes or
duplicates another check's findings. A transaction split in two leaves a project
with no findings at all when the insert fails. `get_project_issues` is what the
issues panel, the MCP summary and the Word export read; the export narrows it to
the workflows the user picked.

The edit and passage columns have their own suite
(`test_issue_edits_persistence.py`), and so do retired workflows
(`test_retired_workflow_filtering.py`) and resolving
(`test_issue_resolve_endpoints.py`).
"""

import uuid
from collections.abc import AsyncIterator
from typing import Any

import pytest
import pytest_asyncio
from sqlalchemy import delete, select
from sqlalchemy.exc import DBAPIError
from sqlmodel import col

from lib.config.database import get_async_db_session
from lib.models.issue import Issue, IssueStatus
from lib.models.project import Project
from lib.models.user import User, UserRole
from lib.models.workflow_run import WorkflowRun, WorkflowRunStatus
from lib.services.issue_persistence import (
    get_project_issues,
    persist_workflow_issues,
    resolve_issue,
)
from lib.workflows.models import DocumentIssue, SeverityEnum, WorkflowRunType

CHECK = WorkflowRunType.FIGURES_TABLES_CHECK
OTHER_CHECK = WorkflowRunType.RECOMMENDATION_CHECK


def _doc_issue(
    title: str,
    workflow_type: WorkflowRunType = CHECK,
    severity: SeverityEnum = SeverityEnum.MEDIUM,
    **fields: Any,
) -> DocumentIssue:
    return DocumentIssue(
        title=title,
        description=f"{title} description",
        severity=severity,
        type=workflow_type,
        **fields,
    )


class Seeded:
    """A user, a revision-2 project, and a run per workflow and revision."""

    def __init__(self) -> None:
        self.user = User(
            id=uuid.uuid4(),
            email=f"issue-persistence-{uuid.uuid4()}@example.com",
            name="Test User",
            role=UserRole.USER,
            show_experimental_features=False,
        )
        self.project = self._project()
        self.other_project = self._project()
        self.runs: dict[tuple[uuid.UUID, WorkflowRunType, int], WorkflowRun] = {}

    def _project(self) -> Project:
        return Project(
            id=uuid.uuid4(), user_id=self.user.id, current_revision=2, title="p"
        )

    def run(self, revision: int = 1) -> WorkflowRun:
        return self.runs[(self.project.id, CHECK, revision)]

    async def persist(
        self,
        issues: list[str | DocumentIssue],
        workflow_type: WorkflowRunType = CHECK,
        revision: int = 1,
        project: Project | None = None,
    ) -> list[Issue]:
        """Persist a run's findings; a bare title becomes a finding of that run."""
        project = project or self.project
        return await persist_workflow_issues(
            workflow_run_id=self.runs[(project.id, workflow_type, revision)].id,
            project_id=project.id,
            workflow_type=workflow_type,
            issues=[
                _doc_issue(i, workflow_type) if isinstance(i, str) else i
                for i in issues
            ],
            revision=revision,
        )

    async def rows(
        self, project: Project | None = None
    ) -> list[tuple[str, IssueStatus]]:
        """Every issue row of a project, archived ones included, sorted by title."""
        project_id = (project or self.project).id
        async with get_async_db_session() as session:
            stmt = select(Issue).where(col(Issue.project_id) == project_id)
            issues = (await session.execute(stmt)).scalars().all()
        return sorted((issue.title, issue.status) for issue in issues)


@pytest_asyncio.fixture
async def seeded() -> AsyncIterator[Seeded]:
    data = Seeded()
    projects = [data.project, data.other_project]
    for project in projects:
        for workflow_type in (CHECK, OTHER_CHECK):
            for revision in (1, 2):
                data.runs[(project.id, workflow_type, revision)] = WorkflowRun(
                    id=uuid.uuid4(),
                    project_id=project.id,
                    type=workflow_type,
                    langgraph_thread_id=str(uuid.uuid4()),
                    status=WorkflowRunStatus.COMPLETED,
                    revision=revision,
                )

    async with get_async_db_session() as session:
        session.add(data.user)
        await session.commit()
    async with get_async_db_session() as session:
        session.add_all(projects)
        await session.commit()
    async with get_async_db_session() as session:
        session.add_all(data.runs.values())
        await session.commit()

    yield data

    # Deleting the projects cascades to their runs and issues.
    project_ids = [project.id for project in projects]
    async with get_async_db_session() as session:
        await session.execute(delete(Project).where(col(Project.id).in_(project_ids)))
        await session.execute(delete(User).where(col(User.id) == data.user.id))
        await session.commit()


@pytest.mark.asyncio
async def test_a_rerun_archives_only_its_own_workflow_and_revision(
    seeded: Seeded,
) -> None:
    await seeded.persist(["first run"])
    await seeded.persist(["other check"], workflow_type=OTHER_CHECK)
    await seeded.persist(["revision 2"], revision=2)
    await seeded.persist(["other project"], project=seeded.other_project)

    await seeded.persist(["second run"])

    assert await seeded.rows() == [
        ("first run", IssueStatus.ARCHIVED),
        ("other check", IssueStatus.ACTIVE),
        ("revision 2", IssueStatus.ACTIVE),
        ("second run", IssueStatus.ACTIVE),
    ]
    assert await seeded.rows(seeded.other_project) == [
        ("other project", IssueStatus.ACTIVE)
    ]


@pytest.mark.asyncio
async def test_a_rerun_that_finds_nothing_clears_the_old_findings(
    seeded: Seeded,
) -> None:
    await seeded.persist(["stale", "also stale"])

    created = await seeded.persist([])

    assert created == []
    assert await get_project_issues(seeded.project.id, revision=1) == []
    assert await seeded.rows() == [
        ("also stale", IssueStatus.ARCHIVED),
        ("stale", IssueStatus.ARCHIVED),
    ]


@pytest.mark.asyncio
async def test_a_resolved_issue_is_archived_by_the_next_run(seeded: Seeded) -> None:
    (old,) = await seeded.persist(["resolved before the rerun"])
    await resolve_issue(old.id, seeded.user.id)

    await seeded.persist(["fresh"])

    assert await seeded.rows() == [
        ("fresh", IssueStatus.ACTIVE),
        ("resolved before the rerun", IssueStatus.ARCHIVED),
    ]


@pytest.mark.asyncio
async def test_a_failed_insert_keeps_the_previous_findings(seeded: Seeded) -> None:
    """Archiving and inserting commit together, or a failure leaves no findings."""
    await seeded.persist(["previous"])
    too_long = _doc_issue("x" * 501)  # issues.title is VARCHAR(500)

    with pytest.raises(DBAPIError):
        await seeded.persist(["would replace it", too_long])

    assert await seeded.rows() == [("previous", IssueStatus.ACTIVE)]


@pytest.mark.asyncio
async def test_a_persisted_issue_carries_its_run_and_finding(seeded: Seeded) -> None:
    finding = _doc_issue(
        "Numbering mismatch",
        severity=SeverityEnum.HIGH,
        long_description="Long",
        suggested_action="Renumber",
        start_line=4,
        end_line=7,
    )
    run = seeded.run(revision=2)

    await persist_workflow_issues(
        workflow_run_id=run.id,
        project_id=seeded.project.id,
        workflow_type=CHECK,
        issues=[finding],
        checkpoint_id="checkpoint-1",
        revision=2,
    )

    (read_back,) = await get_project_issues(seeded.project.id, revision=2)
    expected = {
        "workflow_run_id": run.id,
        "revision": 2,
        "langgraph_checkpoint_id": "checkpoint-1",
        "issue_hash": finding.id,
        "workflow_type": CHECK.value,
        "severity": SeverityEnum.HIGH,
        "title": "Numbering mismatch",
        "description": "Numbering mismatch description",
        "long_description": "Long",
        "suggested_action": "Renumber",
        "start_line": 4,
        "end_line": 7,
        "status": IssueStatus.ACTIVE,
        "resolved_by": None,
    }
    assert {field: getattr(read_back, field) for field in expected} == expected


@pytest.mark.asyncio
async def test_control_characters_are_stripped_from_every_text_field(
    seeded: Seeded,
) -> None:
    """PostgreSQL rejects NUL in text, which LLM and PDF text can carry."""
    finding = DocumentIssue(
        title="Bad\x00 title",
        description="Bad\x01 description\nkept newline",
        long_description="Bad\x7f long",
        suggested_action="Bad\x9f action\tkept tab",
        severity=SeverityEnum.LOW,
        type=CHECK,
    )

    await seeded.persist([finding])

    (issue,) = await get_project_issues(seeded.project.id, revision=1)
    assert issue.title == "Bad title"
    assert issue.description == "Bad description\nkept newline"
    assert issue.long_description == "Bad long"
    assert issue.suggested_action == "Bad action\tkept tab"


@pytest.mark.asyncio
async def test_reads_are_narrowed_to_the_workflows_asked_for(seeded: Seeded) -> None:
    await seeded.persist(["figures"])
    await seeded.persist(["recommendations"], workflow_type=OTHER_CHECK)

    narrowed = await get_project_issues(
        seeded.project.id, revision=1, workflow_types=[OTHER_CHECK]
    )
    everything = await get_project_issues(
        seeded.project.id, revision=1, workflow_types=[]
    )

    assert [issue.title for issue in narrowed] == ["recommendations"]
    assert {issue.title for issue in everything} == {"figures", "recommendations"}


@pytest.mark.asyncio
async def test_unresolved_issues_come_first_most_severe_first(seeded: Seeded) -> None:
    """Severity sorts by the enum's declared order, not alphabetically."""
    created = await seeded.persist(
        [
            _doc_issue("low", severity=SeverityEnum.LOW),
            _doc_issue("high, resolved", severity=SeverityEnum.HIGH),
            _doc_issue("none", severity=SeverityEnum.NONE),
            _doc_issue("medium", severity=SeverityEnum.MEDIUM),
            _doc_issue("high", severity=SeverityEnum.HIGH),
        ]
    )
    await resolve_issue(created[1].id, seeded.user.id)

    issues = await get_project_issues(seeded.project.id, revision=1)

    assert [issue.title for issue in issues] == [
        "high",
        "medium",
        "low",
        "none",
        "high, resolved",
    ]


@pytest.mark.asyncio
async def test_equal_severities_list_the_newest_run_first(seeded: Seeded) -> None:
    await seeded.persist(["older"])
    await seeded.persist(["newer"], workflow_type=OTHER_CHECK)

    issues = await get_project_issues(seeded.project.id, revision=1)

    assert [issue.title for issue in issues] == ["newer", "older"]
