"""A live report's project: which project a live report may use, and when its
document is ready for the first turn."""

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException

from lib.models.project import AccessLevel, Project, ProjectKind
from lib.models.user import User, UserRole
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
            patch.object(projects, "_has_live_report", AsyncMock(return_value=False)),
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

    @pytest.mark.asyncio
    async def test_a_project_that_holds_a_live_report_takes_no_other(self) -> None:
        access = AsyncMock(
            return_value=(_project(ProjectKind.LIVE_REPORT), AccessLevel.WRITE)
        )
        with (
            patch.object(projects, "get_project_access", access),
            patch.object(projects, "_has_live_report", AsyncMock(return_value=True)),
            pytest.raises(HTTPException) as refused,
        ):
            await projects.live_report_project(PROJECT_ID, USER)
        assert refused.value.status_code == 409


class TestProjectDocument:
    @pytest.mark.asyncio
    async def test_the_main_document_of_the_current_revision_is_attached(
        self,
    ) -> None:
        main = MagicMock(file_name="report.docx")
        with (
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

    @pytest.mark.parametrize(
        ("main", "markdown"),
        [(None, "# Report"), (MagicMock(file_name="r.docx"), None), (MagicMock(), " ")],
        ids=["no upload", "not converted yet", "converted to nothing"],
    )
    @pytest.mark.asyncio
    async def test_a_document_not_read_yet_is_not_ready(
        self, main: object, markdown: str | None
    ) -> None:
        with (
            patch.object(
                projects,
                "get_project_by_id",
                AsyncMock(return_value=_project(ProjectKind.LIVE_REPORT)),
            ),
            patch.object(projects, "find_main_file", AsyncMock(return_value=main)),
            patch.object(
                projects,
                "get_main_document_markdown",
                AsyncMock(return_value=markdown),
            ),
            pytest.raises(projects.DocumentNotReady),
        ):
            await projects.project_document(PROJECT_ID)
