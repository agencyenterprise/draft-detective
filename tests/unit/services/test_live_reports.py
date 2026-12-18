"""Live reports, which are projects: which project is one, the conversation it
opens, and when its report is ready for the first turn."""

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException

from lib.models.chat_thread import ChatThreadKind
from lib.models.project import AccessLevel, Project, ProjectKind
from lib.models.user import User, UserRole
from lib.models.workflow_run import WorkflowRunStatus
from lib.services import live_reports as projects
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


class TestLiveReport:
    @pytest.mark.asyncio
    async def test_a_live_report_is_checked_as_its_project(self) -> None:
        project = _project(ProjectKind.LIVE_REPORT)
        access = AsyncMock(return_value=(project, AccessLevel.WRITE))
        with patch.object(projects, "get_project_access", access):
            found = await projects.live_report(PROJECT_ID, USER, AccessLevel.WRITE)
        assert found is project
        access.assert_awaited_once_with(
            str(PROJECT_ID), user=USER, required_level=AccessLevel.WRITE
        )

    @pytest.mark.asyncio
    async def test_a_review_project_is_no_live_report(self) -> None:
        access = AsyncMock(
            return_value=(_project(ProjectKind.REVIEW), AccessLevel.WRITE)
        )
        with (
            patch.object(projects, "get_project_access", access),
            pytest.raises(HTTPException) as refused,
        ):
            await projects.live_report(PROJECT_ID, USER)
        assert refused.value.status_code == 404


class TestOpenConversation:
    @pytest.mark.asyncio
    async def test_the_latest_conversation_is_reused(self) -> None:
        existing = MagicMock()
        create = AsyncMock()
        with (
            patch.object(
                projects, "latest_conversation", AsyncMock(return_value=existing)
            ),
            patch.object(projects.chat_thread_service, "create_thread", create),
        ):
            opened = await projects.open_conversation(
                _project(ProjectKind.LIVE_REPORT), USER
            )
        assert opened is existing
        create.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_the_first_open_creates_it_in_the_project(self) -> None:
        created = MagicMock()
        create = AsyncMock(return_value=created)
        with (
            patch.object(projects, "latest_conversation", AsyncMock(return_value=None)),
            patch.object(projects.chat_thread_service, "create_thread", create),
        ):
            opened = await projects.open_conversation(
                _project(ProjectKind.LIVE_REPORT), USER
            )
        assert opened is created
        create.assert_awaited_once_with(
            USER,
            title="report.docx",
            kind=ChatThreadKind.LIVE_REPORT,
            project_id=PROJECT_ID,
        )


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
