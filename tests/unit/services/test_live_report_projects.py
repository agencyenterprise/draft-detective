"""A live report's project: which project a live report may use, and when its
document is ready for the first turn."""

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException

from lib.models.project import AccessLevel, Project, ProjectKind
from lib.models.user import User, UserRole
from lib.models.workflow_run import WorkflowRunStatus
from lib.services import live_report_projects as projects
from lib.services.chat.history import ChatAttachment

USER = User(
    id=uuid.uuid4(),
    email="reviewer@example.com",
    name="Reviewer",
    role=UserRole.USER,
    show_experimental_features=False,
)
PROJECT_ID = uuid.uuid4()


def _project(kind: ProjectKind, revision: int = 1) -> Project:
    now = datetime.now(UTC)
    return Project(
        id=PROJECT_ID,
        title="report.docx",
        user_id=USER.id,
        kind=kind,
        current_revision=revision,
        created_at=now,
        last_updated_at=now,
    )


class TestLiveReportProject:
    @pytest.mark.asyncio
    async def test_a_live_reports_project_the_user_can_write_to_is_taken(self) -> None:
        project = _project(ProjectKind.LIVE_REPORT)
        access = AsyncMock(return_value=(project, AccessLevel.WRITE))
        with (
            patch.object(projects, "get_project_access", access),
        ):
            assert await projects.live_report_project(PROJECT_ID, USER) is project
        access.assert_awaited_once_with(
            str(PROJECT_ID), user=USER, required_level=AccessLevel.WRITE
        )

    @pytest.mark.asyncio
    async def test_a_review_project_is_refused(self) -> None:
        access = AsyncMock(
            return_value=(_project(ProjectKind.REVIEW), AccessLevel.WRITE)
        )
        with (
            patch.object(projects, "get_project_access", access),
            pytest.raises(HTTPException) as refused,
        ):
            await projects.live_report_project(PROJECT_ID, USER)
        assert refused.value.status_code == 422


class TestReleaseProject:
    """After a live report is deleted, its project goes once nothing uses it."""

    def _uses(self, *thread_ids: uuid.UUID) -> MagicMock:
        result = MagicMock()
        result.first.return_value = (thread_ids[0],) if thread_ids else None
        session = MagicMock()
        session.execute = AsyncMock(return_value=result)
        context = MagicMock()
        context.__aenter__ = AsyncMock(return_value=session)
        context.__aexit__ = AsyncMock(return_value=False)
        return MagicMock(return_value=context)

    @pytest.mark.parametrize(
        ("project", "users", "deleted"),
        [
            (_project(ProjectKind.LIVE_REPORT), (), True),
            (_project(ProjectKind.LIVE_REPORT), (uuid.uuid4(),), False),
            (_project(ProjectKind.REVIEW), (), False),
            (None, (), False),
        ],
        ids=[
            "a live report's, now unused",
            "a live report's, another conversation still in it",
            "a project made on the projects page",
            "already gone",
        ],
    )
    @pytest.mark.asyncio
    async def test_only_an_unused_live_reports_project_goes(
        self, project: Project | None, users: tuple[uuid.UUID, ...], deleted: bool
    ) -> None:
        delete = AsyncMock()
        with (
            patch.object(
                projects, "get_project_by_id", AsyncMock(return_value=project)
            ),
            patch.object(projects, "get_async_db_session", self._uses(*users)),
            patch.object(projects, "delete_project", delete),
        ):
            await projects.release_project(PROJECT_ID, USER)
        if deleted:
            delete.assert_awaited_once_with(str(PROJECT_ID), USER)
        else:
            delete.assert_not_awaited()


class TestReadState:
    def _patches(self, main: object, run: object) -> tuple:
        return (
            patch.object(
                projects,
                "get_project_by_id",
                AsyncMock(return_value=_project(ProjectKind.LIVE_REPORT, revision=2)),
            ),
            patch.object(projects, "find_main_file", AsyncMock(return_value=main)),
            patch.object(
                projects,
                "get_project_workflow_run_by_type",
                AsyncMock(return_value=run),
            ),
        )

    @pytest.mark.parametrize(
        ("main", "status", "state"),
        [
            (None, None, "missing"),
            (MagicMock(), None, "failed"),
            (MagicMock(), WorkflowRunStatus.PENDING, "reading"),
            (MagicMock(), WorkflowRunStatus.RUNNING, "reading"),
            (MagicMock(), WorkflowRunStatus.FAILED, "failed"),
            (MagicMock(), WorkflowRunStatus.CANCELLED, "failed"),
            (MagicMock(), WorkflowRunStatus.COMPLETED, "ready"),
        ],
        ids=[
            "never uploaded",
            "uploaded, never read",
            "waiting to be read",
            "being read",
            "reading failed",
            "reading stopped",
            "read",
        ],
    )
    @pytest.mark.asyncio
    async def test_where_the_document_stands(
        self, main: object, status: WorkflowRunStatus | None, state: str
    ) -> None:
        run = MagicMock(status=status) if status else None
        a, b, c = self._patches(main, run)
        with a, b, c:
            assert await projects.read_state(PROJECT_ID) == state

    @pytest.mark.asyncio
    async def test_a_project_gone_has_nothing_to_read(self) -> None:
        with patch.object(projects, "get_project_by_id", AsyncMock(return_value=None)):
            assert await projects.read_state(PROJECT_ID) == "missing"


class TestProjectDocument:
    @pytest.mark.asyncio
    async def test_the_main_document_of_the_current_revision_is_attached(
        self,
    ) -> None:
        main = MagicMock(file_name="report.docx")
        with (
            patch.object(projects, "read_state", AsyncMock(return_value="ready")),
            patch.object(
                projects,
                "get_project_by_id",
                AsyncMock(return_value=_project(ProjectKind.LIVE_REPORT, revision=2)),
            ),
            patch.object(
                projects, "find_main_file", AsyncMock(return_value=main)
            ) as found,
            patch.object(
                projects,
                "get_main_document_markdown",
                AsyncMock(return_value="# Report"),
            ) as read,
        ):
            document = await projects.project_document(PROJECT_ID)
        assert document == ChatAttachment(name="report.docx", text="# Report")
        found.assert_awaited_once_with(PROJECT_ID, 2)
        read.assert_awaited_once_with(str(PROJECT_ID), 2)

    @pytest.mark.parametrize("state", ["missing", "reading", "failed"])
    @pytest.mark.asyncio
    async def test_a_document_not_ready_says_where_it_stands(self, state: str) -> None:
        with (
            patch.object(projects, "read_state", AsyncMock(return_value=state)),
            pytest.raises(projects.DocumentNotReady) as not_ready,
        ):
            await projects.project_document(PROJECT_ID)
        assert not_ready.value.state == state
