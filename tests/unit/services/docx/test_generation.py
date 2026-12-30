"""Tests for DOCX generation helper functions"""

import contextlib
import uuid
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from lib.models.issue import Issue
from lib.services.docx.comment_anchors import CommentAnchor
from lib.services.docx.edit_export import EditExport
from lib.services.docx.edit_notes import EditNote
from lib.services.docx.manipulator import (
    CommentSeverity,
    DocxComment,
    DocxManipulatorType,
    count_unanchorable_issues,
    issue_to_comment,
)
from lib.services.docx.service import generate_docx
from lib.workflows.models import SeverityEnum, WorkflowRunType
from tests.memory_storage import MemoryStorage

_SERVICE = "lib.services.docx.service"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

_FAKE_PROJECT_ID = uuid.uuid4()
_FAKE_WORKFLOW_RUN_ID = uuid.uuid4()


def _make_issue(
    title: str,
    description: str,
    severity: SeverityEnum,
    workflow_type: WorkflowRunType,
    start_line: int | None = None,
    end_line: int | None = None,
    long_description: str | None = None,
    suggested_action: str | None = None,
) -> Issue:
    """Create an Issue instance for testing without hitting the DB."""
    now = datetime.now(UTC)
    return Issue(
        id=uuid.uuid4(),
        project_id=_FAKE_PROJECT_ID,
        workflow_run_id=_FAKE_WORKFLOW_RUN_ID,
        issue_hash=uuid.uuid4().hex[:64],
        title=title,
        description=description,
        long_description=long_description,
        suggested_action=suggested_action,
        severity=severity,
        workflow_type=workflow_type,
        start_line=start_line,
        end_line=end_line,
        created_at=now,
        updated_at=now,
    )


class TestIssueToComment:
    """Tests for the issue_to_comment function"""

    def test_converts_issue_to_comment_successfully(self):
        issue = _make_issue(
            title="Unsupported Claim",
            description="This claim lacks evidence",
            severity=SeverityEnum.HIGH,
            workflow_type=WorkflowRunType.CLAIM_REFERENCE_VALIDATION_V2,
            start_line=1,
            end_line=3,
        )
        paragraph_line_ranges = {0: (1, 3)}

        comment = issue_to_comment(issue, paragraph_line_ranges)

        assert comment is not None
        assert isinstance(comment, DocxComment)
        assert comment.paragraph_index == 0
        assert "Unsupported Claim" in comment.comment_text
        assert "This claim lacks evidence" in comment.comment_text
        assert comment.severity == CommentSeverity.HIGH
        assert comment.get_author() == "🚨 High Priority"

    def test_a_passage_anchor_moves_the_comment_to_the_passage_paragraph(self):
        issue = _make_issue(
            title="Trigger word",
            description="Certainty language",
            severity=SeverityEnum.MEDIUM,
            workflow_type=WorkflowRunType.CLAIM_REFERENCE_VALIDATION_V2,
            start_line=1,
            end_line=5,
        )
        anchor = CommentAnchor(
            paragraph_index=1,
            find="certainly",
            occurrence=0,
            paragraph_text="It will certainly work.",
        )

        comment = issue_to_comment(issue, {0: (1, 2), 1: (3, 5)}, comment_anchor=anchor)

        assert comment is not None
        assert comment.paragraph_index == 1
        assert comment.anchor == anchor
        assert issue_to_comment(issue, {0: (1, 2), 1: (3, 5)}).anchor is None  # type: ignore[union-attr]

    def test_without_severity_the_comment_names_no_priority(self):
        """A project that doesn't group by severity exports plain Draft Detective comments."""
        issue = _make_issue(
            title="Unsupported Claim",
            description="This claim lacks evidence",
            severity=SeverityEnum.LOW,
            workflow_type=WorkflowRunType.CLAIM_REFERENCE_VALIDATION_V2,
            start_line=1,
            end_line=3,
        )

        comment = issue_to_comment(issue, {0: (1, 3)}, show_severity=False)

        assert comment is not None
        assert comment.get_author() == "Draft Detective"
        assert comment.get_initials() == "DD"
        assert "Priority" not in comment.comment_text

    def test_without_severity_a_passing_check_still_reads_as_passing(self):
        issue = _make_issue(
            title="Abbreviation defined",
            description="Defined at first use",
            severity=SeverityEnum.NONE,
            workflow_type=WorkflowRunType.CLAIM_REFERENCE_VALIDATION_V2,
            start_line=1,
            end_line=3,
        )

        comment = issue_to_comment(issue, {0: (1, 3)}, show_severity=False)

        assert comment is not None
        assert comment.get_author() == "✅ Passing"

    def test_includes_suggested_action_and_long_description_in_order(self):
        """Comment carries description, then suggested action, then long_description."""
        issue = _make_issue(
            title="Reference has incorrect fields",
            description="The publication year does not match public sources.",
            suggested_action="Update the year to 2021.",
            long_description="### Field validations\n\n- **Year**: 2019 → 2021",
            severity=SeverityEnum.HIGH,
            workflow_type=WorkflowRunType.REFERENCE_VALIDATION_V2,
            start_line=1,
            end_line=3,
        )
        paragraph_line_ranges = {0: (1, 3)}

        comment = issue_to_comment(issue, paragraph_line_ranges)

        assert comment is not None
        text = comment.comment_text
        assert text.startswith(
            "**Reference has incorrect fields** · Reference Error Checker\n\n"
        )
        assert "**Suggested action:** Update the year to 2021." in text
        # The markdown heading becomes a bold line a comment can show.
        assert "**Field validations**" in text
        assert "###" not in text
        assert (
            text.index("does not match public sources")
            < text.index("**Suggested action:**")
            < text.index("**Field validations**")
        )

    def test_the_edit_status_comes_before_the_explanation(self):
        """A reader learns first whether the fix is already in the text."""
        issue = _make_issue(
            title="Reference has incorrect fields",
            description="The publication year does not match public sources.",
            long_description="### Field validations",
            severity=SeverityEnum.HIGH,
            workflow_type=WorkflowRunType.REFERENCE_VALIDATION_V2,
            start_line=1,
            end_line=3,
        )
        note = EditNote(
            status="applied",
            pointer="“2019” → “2021”",
            fix="Replace “2019” with “2021”",
            rationale="the year is wrong",
        )

        comment = issue_to_comment(issue, {0: (1, 3)}, edit_notes=[note])

        assert comment is not None
        heading, blank, status = comment.comment_text.split("\n")[:3]
        assert blank == ""
        assert heading == "**Reference has incorrect fields** · Reference Error Checker"
        assert status == "✎ Tracked change in the text: “2019” → “2021”"
        assert "Replace “2019”" not in comment.comment_text

    def test_a_comment_without_edit_notes_ends_with_its_action(self):
        issue = _make_issue(
            title="Unsupported Claim",
            description="This claim lacks evidence",
            suggested_action="Cite a source.",
            severity=SeverityEnum.HIGH,
            workflow_type=WorkflowRunType.CLAIM_REFERENCE_VALIDATION_V2,
            start_line=1,
            end_line=3,
        )

        comment = issue_to_comment(issue, {0: (1, 3)}, edit_notes=[])

        assert comment is not None
        assert "✎" not in comment.comment_text
        assert comment.comment_text.endswith("**Suggested action:** Cite a source.")

    def test_omits_long_description_when_absent(self):
        """No trailing separator/content when long_description is None."""
        issue = _make_issue(
            title="Unsupported Claim",
            description="This claim lacks evidence",
            severity=SeverityEnum.HIGH,
            workflow_type=WorkflowRunType.CLAIM_REFERENCE_VALIDATION_V2,
            start_line=1,
            end_line=3,
        )
        paragraph_line_ranges = {0: (1, 3)}

        comment = issue_to_comment(issue, paragraph_line_ranges)

        assert comment is not None
        assert comment.comment_text.endswith("This claim lacks evidence")

    def test_returns_none_when_line_range_unresolvable(self):
        issue = _make_issue(
            title="Invalid reference",
            description="Reference not found",
            severity=SeverityEnum.HIGH,
            workflow_type=WorkflowRunType.REFERENCE_VALIDATION_V2,
        )

        comment = issue_to_comment(issue, {})

        assert comment is None

    def test_returns_none_when_no_paragraph_overlaps(self):
        issue = _make_issue(
            title="Some issue",
            description="Issue description",
            severity=SeverityEnum.MEDIUM,
            workflow_type=WorkflowRunType.CLAIM_REFERENCE_VALIDATION_V2,
            start_line=100,
            end_line=110,
        )
        paragraph_line_ranges = {0: (1, 10), 1: (11, 20)}

        comment = issue_to_comment(issue, paragraph_line_ranges)

        assert comment is None

    def test_share_link_anchor_uses_line_range(self):
        issue = _make_issue(
            title="Some issue",
            description="Issue description",
            severity=SeverityEnum.HIGH,
            workflow_type=WorkflowRunType.CLAIM_REFERENCE_VALIDATION_V2,
            start_line=5,
            end_line=15,
        )
        paragraph_line_ranges = {0: (1, 20)}

        comment = issue_to_comment(
            issue, paragraph_line_ranges, share_token="share-token-abc"
        )

        assert comment is not None
        assert comment.share_link is not None
        assert comment.share_link.endswith("#L5-15")

    def test_medium_severity_uses_correct_author(self):
        issue = _make_issue(
            title="Partially Supported",
            description="Some evidence found",
            severity=SeverityEnum.MEDIUM,
            workflow_type=WorkflowRunType.CLAIM_REFERENCE_VALIDATION_V2,
            start_line=1,
            end_line=1,
        )
        paragraph_line_ranges = {0: (1, 1)}

        comment = issue_to_comment(issue, paragraph_line_ranges)

        assert comment.severity == CommentSeverity.MEDIUM
        assert comment.get_author() == "⚠️ Medium Priority"
        assert comment.get_initials() == "MP"

    def test_low_severity_uses_correct_author(self):
        issue = _make_issue(
            title="Minor Note",
            description="Just a suggestion",
            severity=SeverityEnum.LOW,
            workflow_type=WorkflowRunType.RECOMMENDATION_CHECK,
            start_line=1,
            end_line=1,
        )
        paragraph_line_ranges = {0: (1, 1)}

        comment = issue_to_comment(issue, paragraph_line_ranges)

        assert comment.severity == CommentSeverity.LOW
        assert comment.get_author() == "💡 Low Priority"
        assert comment.get_initials() == "LP"


class TestUnanchorableIssueAccounting:
    """The count must match what the export actually drops.

    The export skips issues it cannot tie to a paragraph — in `issue_to_comment`
    — and does it silently. The count is what turns that into a log line, so it
    has to agree with the real behaviour rather than approximate it.
    """

    PARAGRAPHS = {0: (1, 2), 1: (3, 5)}

    def _mixed_issues(self):
        return [
            _make_issue(  # anchors
                title="anchored",
                description="d",
                severity=SeverityEnum.LOW,
                workflow_type=WorkflowRunType.RECOMMENDATION_CHECK,
                start_line=3,
                end_line=5,
            ),
            _make_issue(  # no location at all
                title="locationless",
                description="d",
                severity=SeverityEnum.LOW,
                workflow_type=WorkflowRunType.RECOMMENDATION_CHECK,
            ),
            _make_issue(  # has a range, but no paragraph covers it
                title="off the end",
                description="d",
                severity=SeverityEnum.LOW,
                workflow_type=WorkflowRunType.RECOMMENDATION_CHECK,
                start_line=90,
                end_line=95,
            ),
        ]

    def test_counts_are_split_by_cause(self):
        no_range, unmatched = count_unanchorable_issues(
            self._mixed_issues(), self.PARAGRAPHS
        )

        assert (no_range, unmatched) == (1, 1)

    def test_total_matches_what_the_comments_path_drops(self):
        issues = self._mixed_issues()
        comments = [c for i in issues if (c := issue_to_comment(i, self.PARAGRAPHS))]

        no_range, unmatched = count_unanchorable_issues(issues, self.PARAGRAPHS)

        assert no_range + unmatched == len(issues) - len(comments)

    def test_nothing_is_counted_when_every_issue_anchors(self):
        issues = [
            _make_issue(
                title="a",
                description="d",
                severity=SeverityEnum.LOW,
                workflow_type=WorkflowRunType.RECOMMENDATION_CHECK,
                start_line=1,
                end_line=2,
            )
        ]

        assert count_unanchorable_issues(issues, self.PARAGRAPHS) == (0, 0)


@pytest.fixture(autouse=True)
def _stored_main_file(storage: MemoryStorage) -> None:
    storage.put("main.docx", b"PK\x03\x04")  # a zip, as OOXML is


@pytest.mark.asyncio
async def test_the_original_is_served_without_reading_or_converting_it() -> None:
    """So one missing from the storage is the download's 404, not a failed export."""
    project = SimpleNamespace(current_revision=2)
    row = SimpleNamespace(file_path="gone.docx", file_name="report.docx")
    find = AsyncMock(return_value=row)
    with (
        patch(f"{_SERVICE}.get_project_by_id", AsyncMock(return_value=project)),
        patch(f"{_SERVICE}.find_main_file", find),
        patch(f"{_SERVICE}.FileArtifactsService") as artifacts,
    ):
        served = await generate_docx(
            str(_FAKE_PROJECT_ID), None, docx_type="original", revision=1
        )

    assert served == ("gone.docx", "report.docx")
    find.assert_awaited_once_with(str(_FAKE_PROJECT_ID), 1)
    artifacts.assert_not_called()


class TestGenerateDocxRevision:
    """The export follows the revision it was asked for, not just the latest."""

    @staticmethod
    def _patches(tmp_path, current_revision: int = 3, issues=()):
        """Everything `generate_docx` reaches for, stubbed.

        Only the routing matters here -- which revision the file lookup and the
        issue query are given, and what the comments are told -- so the
        manipulator, the file artifacts and the comment builder are stubs.
        """
        project = SimpleNamespace(
            current_revision=current_revision, group_by_severity=True
        )
        stored_file = SimpleNamespace(file_path="main.docx", file_type=DOCX_MIME)
        main_file = SimpleNamespace(
            file_id="main",
            file_name="main.docx",
            markdown="Output increased by 14%.",
        )
        artifacts = MagicMock()
        artifacts.get_main_file = AsyncMock(return_value=main_file)
        manipulator = MagicMock()
        manipulator.get_output_dir = MagicMock(return_value=tmp_path)
        manipulator.add_comments_to_docx = AsyncMock(
            return_value=str(tmp_path / "out.docx")
        )
        return contextlib.ExitStack(), {
            "get_project_by_id": patch(
                f"{_SERVICE}.get_project_by_id", AsyncMock(return_value=project)
            ),
            "FileArtifactsService": patch(
                f"{_SERVICE}.FileArtifactsService", MagicMock(return_value=artifacts)
            ),
            "get_file_by_id": patch(
                f"{_SERVICE}.get_file_by_id", AsyncMock(return_value=stored_file)
            ),
            "build_paragraph_line_ranges": patch(
                f"{_SERVICE}.build_paragraph_line_ranges",
                AsyncMock(return_value={0: (1, 1)}),
            ),
            "get_project_issues": patch(
                f"{_SERVICE}.get_project_issues", AsyncMock(return_value=list(issues))
            ),
            "issue_to_comment": patch(
                f"{_SERVICE}.issue_to_comment", MagicMock(return_value=None)
            ),
            "docx_manipulator_service": patch(
                f"{_SERVICE}.docx_manipulator_service", manipulator
            ),
        }

    async def _generate(self, tmp_path, **kwargs):
        stack, patches = self._patches(
            tmp_path,
            kwargs.pop("current_revision", 3),
            kwargs.pop("issues", ()),
        )
        with stack:
            entered = {name: stack.enter_context(p) for name, p in patches.items()}
            path, _ = await generate_docx(
                project_id=str(_FAKE_PROJECT_ID),
                share_token=kwargs.pop("share_token", None),
                docx_type=kwargs.pop("docx_type", DocxManipulatorType.COMMENTS),
                **kwargs,
            )
        return path, entered

    @pytest.mark.asyncio
    async def test_the_requested_revision_reaches_the_file_and_the_issues(
        self, tmp_path
    ):
        _, mocks = await self._generate(tmp_path, revision=2)

        assert mocks["FileArtifactsService"].call_args.kwargs["revision"] == 2
        assert mocks["get_project_issues"].await_args.kwargs["revision"] == 2

    @pytest.mark.asyncio
    async def test_no_revision_means_the_projects_current_one(self, tmp_path):
        _, mocks = await self._generate(tmp_path)

        assert mocks["FileArtifactsService"].call_args.kwargs["revision"] == 3
        assert mocks["get_project_issues"].await_args.kwargs["revision"] == 3

    @pytest.mark.asyncio
    async def test_the_file_lookup_is_told_the_revision_by_name(self, tmp_path):
        # Not left to the service's default: without an explicit revision the
        # lookup falls back to the document-processing state when the row has
        # no cached markdown, and that state is always the current revision --
        # so a historical export would serve the current revision's file.
        _, mocks = await self._generate(tmp_path, revision=1)
        artifacts = mocks["FileArtifactsService"].return_value

        assert artifacts.get_main_file.await_args.kwargs == {"revision": 1}

    @pytest.mark.asyncio
    async def test_the_file_lookup_defaults_to_the_projects_current_revision(
        self, tmp_path
    ):
        _, mocks = await self._generate(tmp_path)
        artifacts = mocks["FileArtifactsService"].return_value

        assert artifacts.get_main_file.await_args.kwargs == {"revision": 3}

    @pytest.mark.asyncio
    async def test_a_revision_the_project_does_not_have_is_refused(self, tmp_path):
        with pytest.raises(ValueError, match="does not exist"):
            await self._generate(tmp_path, revision=4)
        with pytest.raises(ValueError, match="does not exist"):
            await self._generate(tmp_path, revision=0)


class TestShareLinksInAHistoricalExport:
    """A share link opens the current revision, so an old export gets none."""

    @staticmethod
    def _issue():
        return _make_issue(
            title="Unsupported Claim",
            description="This claim lacks evidence",
            severity=SeverityEnum.HIGH,
            workflow_type=WorkflowRunType.CLAIM_REFERENCE_VALIDATION_V2,
            start_line=1,
            end_line=1,
        )

    async def _share_token_used(self, tmp_path, **kwargs):
        _, mocks = await TestGenerateDocxRevision()._generate(
            tmp_path,
            issues=[self._issue()],
            share_token="tok",
            docx_type=DocxManipulatorType.COMMENTS_WITH_LINKS,
            include_edits=False,
            **kwargs,
        )
        (call,) = mocks["issue_to_comment"].call_args_list
        return call.args[2]

    @pytest.mark.asyncio
    async def test_an_earlier_revision_gets_comments_without_links(self, tmp_path):
        assert (
            await self._share_token_used(tmp_path, current_revision=2, revision=1)
            is None
        )

    @pytest.mark.asyncio
    async def test_the_current_revision_still_gets_its_links(self, tmp_path):
        assert (
            await self._share_token_used(tmp_path, current_revision=2, revision=2)
            == "tok"
        )
        assert await self._share_token_used(tmp_path, current_revision=2) == "tok"


class TestGenerateDocxWithoutTrackedChanges:
    @pytest.mark.asyncio
    async def test_comments_only_plans_nothing_and_writes_no_redlines(self, tmp_path):
        stack, patches = TestGenerateDocxRevision._patches(tmp_path)
        plan = AsyncMock()
        write = AsyncMock()
        with stack:
            entered = {name: stack.enter_context(p) for name, p in patches.items()}
            stack.enter_context(patch(f"{_SERVICE}.plan_edit_export", plan))
            stack.enter_context(patch(f"{_SERVICE}.write_edit_export", write))
            await generate_docx(
                project_id=str(_FAKE_PROJECT_ID),
                share_token=None,
                docx_type=DocxManipulatorType.COMMENTS,
                include_edits=False,
            )

        plan.assert_not_awaited()
        write.assert_not_awaited()
        entered["docx_manipulator_service"].add_comments_to_docx.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_with_tracked_changes_the_edits_are_planned_and_written(
        self, tmp_path
    ):
        stack, patches = TestGenerateDocxRevision._patches(tmp_path)
        export = EditExport()
        plan = AsyncMock(return_value=export)
        write = AsyncMock(return_value=str(tmp_path / "out.docx"))
        with stack:
            for one in patches.values():
                stack.enter_context(one)
            stack.enter_context(patch(f"{_SERVICE}.plan_edit_export", plan))
            stack.enter_context(patch(f"{_SERVICE}.write_edit_export", write))
            path, _ = await generate_docx(
                project_id=str(_FAKE_PROJECT_ID),
                share_token=None,
                docx_type=DocxManipulatorType.COMMENTS,
                include_edits=True,
            )

        plan.assert_awaited_once()
        write.assert_awaited_once()
        assert write.await_args.args[1] is export
        assert path == str(tmp_path / "out.docx")

    @pytest.mark.asyncio
    async def test_each_write_of_the_comments_gets_its_own_file(self, tmp_path):
        stack, patches = TestGenerateDocxRevision._patches(tmp_path)

        async def write_twice(issues, export, write_comments, *args, **kwargs):
            await write_comments(export)
            return await write_comments(export)

        with stack:
            entered = {name: stack.enter_context(p) for name, p in patches.items()}
            stack.enter_context(
                patch(
                    f"{_SERVICE}.plan_edit_export",
                    AsyncMock(return_value=EditExport()),
                )
            )
            stack.enter_context(
                patch(
                    f"{_SERVICE}.write_edit_export", AsyncMock(side_effect=write_twice)
                )
            )
            await generate_docx(
                project_id=str(_FAKE_PROJECT_ID),
                share_token=None,
                docx_type=DocxManipulatorType.COMMENTS,
                include_edits=True,
            )

        calls = entered["docx_manipulator_service"].add_comments_to_docx.await_args_list
        run_ids = {call.kwargs["workflow_run_id"] for call in calls}
        assert len(calls) == 2
        assert len(run_ids) == 2
