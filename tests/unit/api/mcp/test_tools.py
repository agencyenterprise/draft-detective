"""Unit tests for MCP tool functions with mocked service dependencies."""

import asyncio
import json
import logging
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import jwt as pyjwt
import pytest
from fastmcp.utilities.types import File

import lib.api.mcp.auth as _mcp_auth_mod
from lib.api.mcp.serialization import build_gate_required_payload
from lib.api.services.workflow_runner import WorkflowGateRequiredError
from lib.services.docx.service import UnsupportedMainFileError
from lib.services.file_artifacts_service.file_artifacts_service import (
    MainFileNotFoundError,
)
from lib.services.projects.revisions import RevisionNotFoundError
from lib.workflows.models import SeverityEnum
from lib.workflows.reference_file_matching.state import MatchSource, ReferenceFileMatch

# Patch auth factory before importing the MCP module (see test_server.py).
_orig = _mcp_auth_mod.create_mcp_auth
_mcp_auth_mod.create_mcp_auth = lambda: None

from lib.api.mcp.helpers import (  # noqa: E402
    RequestRejected,
    build_project_url,
    build_settings_url,
    build_tus_url,
    rejecting_bad_requests,
    require_api_key,
    resolve_user,
)
from lib.api.mcp.tools.files import (  # noqa: E402
    export_project_docx,
    list_project_files,
    remove_reference_file,
)
from lib.api.mcp.tools.projects import (  # noqa: E402
    create_project,
    get_project,
    list_projects,
)
from lib.api.mcp.tools.revisions import (  # noqa: E402
    create_revision,
    list_revisions,
)
from lib.api.mcp.tools.uploads import (  # noqa: E402
    get_tus_upload_credentials,
)
from lib.api.mcp.tools.workflows import (  # noqa: E402
    _parse_workflow_types,
    _run_with_progress,
    run_workflow,
)
from lib.models.file import FileRole  # noqa: E402
from lib.models.workflow_run import WorkflowRunStatus, WorkflowRunType  # noqa: E402

_mcp_auth_mod.create_mcp_auth = _orig


def _make_token(email: str = "alice@example.com", name: str = "Alice") -> MagicMock:
    token = MagicMock()
    token.claims = {"email": email, "name": name}
    return token


def _make_project(project_id: str = "p1", revision: int = 1) -> MagicMock:
    project = MagicMock()
    project.id = project_id
    project.current_revision = revision
    return project


def _make_user(email: str = "alice@example.com", name: str = "Alice") -> MagicMock:
    user = MagicMock()
    user.email = email
    user.name = name
    user.id = uuid4()
    return user


# --- build_project_url ---


def test_build_project_url():
    url = build_project_url("abc-123")
    assert url.endswith("/projects/abc-123")
    assert not url.endswith("//projects/abc-123")


def test_build_project_url_strips_trailing_slash():
    with patch("lib.api.mcp.helpers.env_config") as mock_cfg:
        mock_cfg.FRONTEND_URL = "https://app.example.com/"
        result = build_project_url("proj-1")
    assert result == "https://app.example.com/projects/proj-1"


# --- build_settings_url ---


def test_build_settings_url():
    url = build_settings_url()
    assert url.endswith("/account")
    assert not url.endswith("//account")


def test_build_settings_url_strips_trailing_slash():
    with patch("lib.api.mcp.helpers.env_config") as mock_cfg:
        mock_cfg.FRONTEND_URL = "https://app.example.com/"
        result = build_settings_url()
    assert result == "https://app.example.com/account"


# --- require_api_key ---


def test_require_api_key_passes_when_user_has_encrypted_key():
    user = _make_user()
    user.encrypted_openai_api_key = "some-encrypted-value"
    with patch("lib.api.mcp.helpers.env_config") as mock_cfg:
        mock_cfg.OPENAI_API_KEY = None
        require_api_key(user)  # should not raise


def test_require_api_key_passes_when_env_has_key():
    user = _make_user()
    user.encrypted_openai_api_key = None
    with patch("lib.api.mcp.helpers.env_config") as mock_cfg:
        mock_cfg.OPENAI_API_KEY = "sk-env-key"
        require_api_key(user)  # should not raise


def test_require_api_key_raises_when_no_key_anywhere():
    user = _make_user()
    user.encrypted_openai_api_key = None
    with patch("lib.api.mcp.helpers.env_config") as mock_cfg:
        mock_cfg.OPENAI_API_KEY = None
        mock_cfg.FRONTEND_URL = "https://app.example.com"
        with pytest.raises(RequestRejected, match="Settings page"):
            require_api_key(user)


def test_require_api_key_error_message_contains_email():
    user = _make_user(email="carol@example.com")
    user.encrypted_openai_api_key = None
    with patch("lib.api.mcp.helpers.env_config") as mock_cfg:
        mock_cfg.OPENAI_API_KEY = None
        mock_cfg.FRONTEND_URL = "https://app.example.com"
        with pytest.raises(RequestRejected, match="carol@example.com"):
            require_api_key(user)


# --- resolve_user ---


@pytest.mark.asyncio
async def test_resolve_user_calls_get_or_create():
    mock_user = _make_user()
    token = _make_token()

    with patch(
        "lib.api.mcp.helpers.get_or_create_user_by_email",
        new=AsyncMock(return_value=mock_user),
    ) as mock_get:
        result = await resolve_user(token)

    mock_get.assert_awaited_once_with(email="alice@example.com", name="Alice")
    assert result is mock_user


@pytest.mark.asyncio
async def test_resolve_user_raises_when_email_missing():
    token = MagicMock()
    token.claims = {"name": "No Email"}

    with pytest.raises(RuntimeError, match="Token missing 'email' claim"):
        await resolve_user(token)


@pytest.mark.asyncio
async def test_resolve_user_falls_back_email_as_name():
    token = MagicMock()
    token.claims = {"email": "bob@example.com"}
    mock_user = _make_user(email="bob@example.com", name="bob@example.com")

    with patch(
        "lib.api.mcp.helpers.get_or_create_user_by_email",
        new=AsyncMock(return_value=mock_user),
    ) as mock_get:
        await resolve_user(token)

    mock_get.assert_awaited_once_with(email="bob@example.com", name="bob@example.com")


@pytest.mark.asyncio
async def test_resolve_user_azure_preferred_username_top_level():
    """Azure v2.0 tokens expose preferred_username at the top level."""
    token = MagicMock()
    token.claims = {"preferred_username": "jane@example.com", "name": "Jane Doe"}
    mock_user = _make_user(email="jane@example.com", name="Jane Doe")

    with patch(
        "lib.api.mcp.helpers.get_or_create_user_by_email",
        new=AsyncMock(return_value=mock_user),
    ) as mock_get:
        result = await resolve_user(token)

    mock_get.assert_awaited_once_with(email="jane@example.com", name="Jane Doe")
    assert result is mock_user


@pytest.mark.asyncio
async def test_resolve_user_azure_preferred_username_no_name():
    """Falls back to preferred_username as the display name."""
    token = MagicMock()
    token.claims = {"preferred_username": "jane@example.com"}
    mock_user = _make_user(email="jane@example.com", name="jane@example.com")

    with patch(
        "lib.api.mcp.helpers.get_or_create_user_by_email",
        new=AsyncMock(return_value=mock_user),
    ) as mock_get:
        result = await resolve_user(token)

    mock_get.assert_awaited_once_with(email="jane@example.com", name="jane@example.com")
    assert result is mock_user


@pytest.mark.asyncio
async def test_resolve_user_azure_upstream_claims_email():
    """FastMCP reference JWT embeds Azure claims under upstream_claims."""
    token = MagicMock()
    token.claims = {
        "upstream_claims": {"email": "jane@example.com", "name": "Jane Doe"}
    }
    mock_user = _make_user(email="jane@example.com", name="Jane Doe")

    with patch(
        "lib.api.mcp.helpers.get_or_create_user_by_email",
        new=AsyncMock(return_value=mock_user),
    ) as mock_get:
        result = await resolve_user(token)

    mock_get.assert_awaited_once_with(email="jane@example.com", name="Jane Doe")
    assert result is mock_user


@pytest.mark.asyncio
async def test_resolve_user_azure_upstream_claims_preferred_username():
    """Falls back to upstream_claims.preferred_username when no email."""
    token = MagicMock()
    token.claims = {"upstream_claims": {"preferred_username": "jane@example.com"}}
    mock_user = _make_user(email="jane@example.com", name="jane@example.com")

    with patch(
        "lib.api.mcp.helpers.get_or_create_user_by_email",
        new=AsyncMock(return_value=mock_user),
    ) as mock_get:
        result = await resolve_user(token)

    mock_get.assert_awaited_once_with(email="jane@example.com", name="jane@example.com")
    assert result is mock_user


@pytest.mark.asyncio
async def test_resolve_user_email_takes_priority_over_preferred_username():
    """Top-level email wins over preferred_username."""
    token = MagicMock()
    token.claims = {
        "email": "official@example.com",
        "preferred_username": "alias@example.com",
        "name": "Jane Doe",
    }
    mock_user = _make_user(email="official@example.com", name="Jane Doe")

    with patch(
        "lib.api.mcp.helpers.get_or_create_user_by_email",
        new=AsyncMock(return_value=mock_user),
    ) as mock_get:
        result = await resolve_user(token)

    mock_get.assert_awaited_once_with(email="official@example.com", name="Jane Doe")
    assert result is mock_user


@pytest.mark.asyncio
async def test_resolve_user_raises_when_no_email_anywhere():
    token = MagicMock()
    token.claims = {"name": "No Email User", "upstream_claims": {"name": "No Email"}}

    with pytest.raises(RuntimeError, match="Token missing 'email' claim"):
        await resolve_user(token)


@pytest.mark.asyncio
async def test_resolve_user_raises_when_preferred_username_not_email():
    token = MagicMock()
    token.claims = {"preferred_username": "jdoe"}

    with pytest.raises(RuntimeError, match="not a valid email address"):
        await resolve_user(token)


# --- create_project ---


@pytest.mark.asyncio
async def test_create_project_returns_ids_and_url():
    user = _make_user()
    project = MagicMock()
    project.id = uuid4()
    file_record = MagicMock()
    file_record.id = uuid4()
    ctx = AsyncMock()

    with (
        patch("lib.api.mcp.helpers.resolve_user", new=AsyncMock(return_value=user)),
        patch(
            "lib.api.mcp.tools.projects.create_project_record",
            new=AsyncMock(return_value=project),
        ),
        patch(
            "lib.api.mcp.tools.projects.finalize_file",
            new=AsyncMock(return_value=file_record),
        ),
    ):
        raw = await create_project(
            title="Test", content_markdown="# Hello", ctx=ctx, token=_make_token()
        )

    data = json.loads(raw)
    assert data["project_id"] == str(project.id)
    assert data["file_id"] == str(file_record.id)
    assert data["project_url"].endswith(f"/projects/{project.id}")


# --- run_workflow ---


@pytest.mark.asyncio
async def test_run_workflow_rejects_invalid_type():
    with (
        patch(
            "lib.api.mcp.helpers.resolve_user", new=AsyncMock(return_value=_make_user())
        ),
    ):
        with pytest.raises(
            RequestRejected, match="Unknown workflow_type 'nonexistent'"
        ):
            await run_workflow(
                project_id="p1",
                workflow_types=["nonexistent"],
                ctx=AsyncMock(),
                token=_make_token(),
            )


@pytest.mark.asyncio
async def test_run_workflow_delegates_to_blocking_runner():
    user = _make_user()
    project_json = json.dumps({"id": "p1", "project_url": "http://x/projects/p1"})

    with (
        patch("lib.api.mcp.helpers.resolve_user", new=AsyncMock(return_value=user)),
        patch(
            "lib.api.mcp.tools.workflows.get_project_access",
            new=AsyncMock(return_value=(_make_project(), MagicMock())),
        ),
        patch(
            "lib.api.mcp.tools.workflows.run_multiple_workflows_blocking",
            new=AsyncMock(),
        ) as mock_run,
        patch(
            "lib.api.mcp.serialization.get_project_summary_json",
            new=AsyncMock(return_value=project_json),
        ),
    ):
        result = await run_workflow(
            project_id="p1",
            workflow_types=["document_processing"],
            ctx=AsyncMock(),
            token=_make_token(),
        )

    mock_run.assert_awaited_once()
    assert json.loads(result)["id"] == "p1"


@pytest.mark.asyncio
async def test_run_workflow_passes_approve_human_steps_to_runner():
    user = _make_user()
    project_json = json.dumps({"id": "p1", "project_url": "http://x/projects/p1"})

    with (
        patch("lib.api.mcp.helpers.resolve_user", new=AsyncMock(return_value=user)),
        patch(
            "lib.api.mcp.tools.workflows.get_project_access",
            new=AsyncMock(return_value=(_make_project(), MagicMock())),
        ),
        patch(
            "lib.api.mcp.tools.workflows.run_multiple_workflows_blocking",
            new=AsyncMock(),
        ) as mock_run,
        patch(
            "lib.api.mcp.serialization.get_project_summary_json",
            new=AsyncMock(return_value=project_json),
        ),
    ):
        await run_workflow(
            project_id="p1",
            workflow_types=["document_processing"],
            approve_human_steps=True,
            ctx=AsyncMock(),
            token=_make_token(),
        )

    mock_run.assert_awaited_once()
    assert mock_run.await_args.kwargs["approve_human_steps"] is True


@pytest.mark.asyncio
async def test_run_workflow_returns_human_approval_required_payload():
    user = _make_user()
    err = WorkflowGateRequiredError(
        project_id="p1",
        pending_human_approval=[WorkflowRunType.CLAIM_REFERENCE_VALIDATION_V2],
        pending_web_search=[],
    )

    with (
        patch("lib.api.mcp.helpers.resolve_user", new=AsyncMock(return_value=user)),
        patch(
            "lib.api.mcp.tools.workflows.get_project_access",
            new=AsyncMock(return_value=(_make_project(), MagicMock())),
        ),
        patch(
            "lib.api.mcp.tools.workflows.run_multiple_workflows_blocking",
            new=AsyncMock(side_effect=err),
        ),
        patch(
            "lib.api.mcp.serialization.get_project_summary_json",
            new=AsyncMock(),
        ) as mock_details,
    ):
        result = await run_workflow(
            project_id="p1",
            workflow_types=["claim_reference_validation_v2"],
            ctx=AsyncMock(),
            token=_make_token(),
        )

    data = json.loads(result)
    assert data["status"] == "approval_required"
    assert data["project_id"] == "p1"
    assert "p1" in data["project_url"]
    assert data["pending_human_approval"] == [
        WorkflowRunType.CLAIM_REFERENCE_VALIDATION_V2.value
    ]
    assert data["pending_web_search"] == []
    assert data["retry_workflow_types"] == [
        WorkflowRunType.CLAIM_REFERENCE_VALIDATION_V2.value
    ]
    assert "approve_human_steps=true" in data["message"]
    assert "workflow_types=['claim_reference_validation_v2']" in data["message"]
    assert "same arguments" not in data["message"]
    mock_details.assert_not_awaited()


@pytest.mark.asyncio
async def test_run_workflow_passes_approve_web_search_to_runner():
    user = _make_user()
    project_json = json.dumps({"id": "p1", "project_url": "http://x/projects/p1"})

    with (
        patch("lib.api.mcp.helpers.resolve_user", new=AsyncMock(return_value=user)),
        patch(
            "lib.api.mcp.tools.workflows.get_project_access",
            new=AsyncMock(return_value=(_make_project(), MagicMock())),
        ),
        patch(
            "lib.api.mcp.tools.workflows.run_multiple_workflows_blocking",
            new=AsyncMock(),
        ) as mock_run,
        patch(
            "lib.api.mcp.serialization.get_project_summary_json",
            new=AsyncMock(return_value=project_json),
        ),
    ):
        await run_workflow(
            project_id="p1",
            workflow_types=["reference_validation_v2"],
            approve_web_search=True,
            ctx=AsyncMock(),
            token=_make_token(),
        )

    mock_run.assert_awaited_once()
    assert mock_run.await_args.kwargs["approve_web_search"] is True


@pytest.mark.asyncio
async def test_run_workflow_returns_web_search_required_payload():
    user = _make_user()
    err = WorkflowGateRequiredError(
        project_id="p1",
        pending_human_approval=[],
        pending_web_search=[WorkflowRunType.REFERENCE_VALIDATION_V2],
    )

    with (
        patch("lib.api.mcp.helpers.resolve_user", new=AsyncMock(return_value=user)),
        patch(
            "lib.api.mcp.tools.workflows.get_project_access",
            new=AsyncMock(return_value=(_make_project(), MagicMock())),
        ),
        patch(
            "lib.api.mcp.tools.workflows.run_multiple_workflows_blocking",
            new=AsyncMock(side_effect=err),
        ),
        patch(
            "lib.api.mcp.serialization.get_project_summary_json",
            new=AsyncMock(),
        ) as mock_details,
    ):
        result = await run_workflow(
            project_id="p1",
            workflow_types=["reference_validation_v2"],
            ctx=AsyncMock(),
            token=_make_token(),
        )

    data = json.loads(result)
    assert data["status"] == "approval_required"
    assert data["pending_human_approval"] == []
    assert data["pending_web_search"] == [WorkflowRunType.REFERENCE_VALIDATION_V2.value]
    assert data["retry_workflow_types"] == [
        WorkflowRunType.REFERENCE_VALIDATION_V2.value
    ]
    assert "approve_web_search=true" in data["message"]
    assert "approve_human_steps=true" not in data["message"]
    mock_details.assert_not_awaited()


def test_gate_payload_retry_list_covers_both_gates_without_duplicates():
    err = WorkflowGateRequiredError(
        project_id="p1",
        pending_human_approval=[WorkflowRunType.CLAIM_REFERENCE_VALIDATION_V2],
        pending_web_search=[
            WorkflowRunType.REFERENCE_VALIDATION_V2,
            WorkflowRunType.REFERENCE_DOWNLOADER,
            WorkflowRunType.REFERENCE_VALIDATION_V2,
        ],
    )

    data = build_gate_required_payload(err)

    assert data["retry_workflow_types"] == [
        "claim_reference_validation_v2",
        "reference_validation_v2",
        "reference_downloader",
    ]
    assert "approve_human_steps=true and approve_web_search=true" in data["message"]
    assert "Do NOT resend the workflow types that completed" in data["message"]


def test_gate_payload_when_nothing_started_retries_the_original_request():
    requested = [
        WorkflowRunType.ABBREVIATION_SCAN_V2,
        WorkflowRunType.REFERENCE_VALIDATION_V2,
        WorkflowRunType.CLAIM_REFERENCE_VALIDATION_V2,
    ]
    err = WorkflowGateRequiredError(
        project_id="p1",
        pending_human_approval=[WorkflowRunType.CLAIM_REFERENCE_VALIDATION_V2],
        pending_web_search=[WorkflowRunType.REFERENCE_VALIDATION_V2],
        nothing_started=True,
        # A client may repeat a type; the retry list is a normalized copy.
        retry_workflow_types=requested + [WorkflowRunType.ABBREVIATION_SCAN_V2],
    )

    data = build_gate_required_payload(err)

    assert data["retry_workflow_types"] == [w.value for w in requested]
    assert data["message"].startswith("No workflow has been started yet")
    assert "Human approval will also be required" in data["message"]
    assert "approve_human_steps=true and approve_web_search=true" in data["message"]
    assert "Do NOT resend" not in data["message"]
    assert data["completed_workflows"] == []
    assert data["unsuccessful_workflows"] == {}


def test_gate_payload_reports_completed_and_failed_ungated_workflows():
    """Mid-flight, the message must reflect the run records: a failed ungated
    run is named as such, never folded into 'already completed'."""
    err = WorkflowGateRequiredError(
        project_id="p1",
        pending_human_approval=[WorkflowRunType.CLAIM_REFERENCE_VALIDATION_V2],
        pending_web_search=[],
        completed_workflows=[
            WorkflowRunType.DOCUMENT_PROCESSING,
            WorkflowRunType.ABBREVIATION_SCAN_V2,
        ],
        unsuccessful_workflows={
            WorkflowRunType.REFERENCE_EXTRACTION: WorkflowRunStatus.FAILED
        },
    )

    data = build_gate_required_payload(err)

    assert data["completed_workflows"] == [
        "document_processing",
        "abbreviation_scan_v2",
    ]
    assert data["unsuccessful_workflows"] == {"reference_extraction": "failed"}
    assert (
        "Completed: ['document_processing', 'abbreviation_scan_v2']" in data["message"]
    )
    assert "Did NOT complete: {'reference_extraction': 'failed'}" in data["message"]
    assert "already run to completion" not in data["message"]
    assert "Do NOT resend the workflow types that completed" in data["message"]


@pytest.mark.asyncio
async def test_run_workflow_raises_when_no_api_key():
    user = _make_user()
    user.encrypted_openai_api_key = None

    with (
        patch("lib.api.mcp.helpers.resolve_user", new=AsyncMock(return_value=user)),
        patch("lib.api.mcp.helpers.env_config") as mock_cfg,
    ):
        mock_cfg.OPENAI_API_KEY = None
        mock_cfg.FRONTEND_URL = "https://app.example.com"
        with pytest.raises(RequestRejected, match="Settings page"):
            await run_workflow(
                project_id="p1",
                workflow_types=["document_processing"],
                ctx=AsyncMock(),
                token=_make_token(),
            )


# --- run_workflow: progress ---


def _run(run_type: str, status: str) -> MagicMock:
    run = MagicMock()
    run.id = uuid4()
    # Mirror the DB: WorkflowRun.type is a String column and comes back as a
    # plain str, status is a Postgres enum and comes back as the enum.
    run.type = WorkflowRunType(run_type).value
    run.status = WorkflowRunStatus(status)
    run.started_at = None
    run.completed_at = None
    run.failure_reason = None
    run.failure_message = None
    return run


@pytest.mark.asyncio
async def test_run_workflow_reports_progress_while_the_batch_runs():
    """A blocking call must not stay silent: clients abort idle remote calls,
    and a progress notification resets that clock."""
    user = _make_user()
    ctx = AsyncMock()

    async def slow_batch(*args, **kwargs):
        await asyncio.sleep(0.05)

    with (
        patch("lib.api.mcp.helpers.resolve_user", new=AsyncMock(return_value=user)),
        patch(
            "lib.api.mcp.tools.workflows.get_project_access",
            new=AsyncMock(return_value=(_make_project(), MagicMock())),
        ),
        patch(
            "lib.api.mcp.tools.workflows.run_multiple_workflows_blocking",
            new=AsyncMock(side_effect=slow_batch),
        ),
        patch("lib.api.mcp.tools.workflows.PROGRESS_INTERVAL_SECONDS", 0.01),
        patch(
            "lib.api.mcp.tools.workflows.get_project_run_summaries",
            new=AsyncMock(
                return_value=[
                    _run("document_processing", "completed"),
                    _run("abbreviation_scan_v2", "running"),
                ]
            ),
        ),
        patch(
            "lib.api.mcp.serialization.get_project_summary_json",
            new=AsyncMock(return_value=json.dumps({"id": "p1"})),
        ),
    ):
        await run_workflow(
            project_id="p1",
            workflow_types=["abbreviation_scan_v2"],
            ctx=ctx,
            token=_make_token(),
        )

    assert ctx.report_progress.await_count >= 1
    kwargs = ctx.report_progress.await_args.kwargs
    assert kwargs["progress"] == 1 and kwargs["total"] == 2
    assert "abbreviation_scan_v2" in kwargs["message"]


@pytest.mark.asyncio
async def test_run_workflow_cancellation_cancels_the_batch():
    """asyncio.wait does not propagate cancellation to the task it waits on.
    When the client abandons the call, the batch must be cancelled too, or it
    keeps making paid model calls with nobody listening."""

    async def never_finishes():
        await asyncio.sleep(3600)

    runner = asyncio.ensure_future(never_finishes())
    wrapper = asyncio.ensure_future(_run_with_progress(AsyncMock(), "p1", 1, runner))
    await asyncio.sleep(0)  # let the wrapper start waiting
    wrapper.cancel()
    with pytest.raises(asyncio.CancelledError):
        await wrapper

    assert runner.cancelled()


# --- list_projects ---


@pytest.mark.asyncio
async def test_list_projects_returns_project_list():
    user = _make_user()
    project_item = MagicMock()
    project_item.project.id = uuid4()
    project_item.project.title = "My Project"
    page = MagicMock(items=[project_item], total=1)

    with (
        patch("lib.api.mcp.helpers.resolve_user", new=AsyncMock(return_value=user)),
        patch(
            "lib.api.mcp.tools.projects.get_user_projects",
            new=AsyncMock(return_value=page),
        ) as get_projects,
    ):
        raw = await list_projects(search="My", token=_make_token())

    get_projects.assert_awaited_once_with(user, search="My", limit=50, offset=0)
    data = json.loads(raw)
    assert data["total"] == 1
    assert len(data["items"]) == 1
    assert data["items"][0]["title"] == "My Project"
    assert data["items"][0]["project_id"] == str(project_item.project.id)
    assert "/projects/" in data["items"][0]["project_url"]


@pytest.mark.asyncio
async def test_list_projects_returns_empty_list_when_no_projects():
    user = _make_user()

    with (
        patch("lib.api.mcp.helpers.resolve_user", new=AsyncMock(return_value=user)),
        patch(
            "lib.api.mcp.tools.projects.get_user_projects",
            new=AsyncMock(return_value=MagicMock(items=[], total=0)),
        ),
    ):
        raw = await list_projects(token=_make_token())

    assert json.loads(raw) == {"total": 0, "items": []}


def _make_aiofiles_open_mock(read_data: bytes) -> MagicMock:
    """Return a mock for aiofiles.open that yields a file-like object returning read_data."""
    mock_file = AsyncMock()
    mock_file.read.return_value = read_data
    mock_open = MagicMock()
    mock_open.return_value.__aenter__ = AsyncMock(return_value=mock_file)
    mock_open.return_value.__aexit__ = AsyncMock(return_value=False)
    return mock_open


# --- export_project_docx ---


@pytest.mark.asyncio
async def test_export_project_docx_returns_file():
    user = _make_user()
    project_id = str(uuid4())
    fake_docx = b"PK\x03\x04fake-docx-bytes"

    with (
        patch("lib.api.mcp.helpers.resolve_user", new=AsyncMock(return_value=user)),
        patch(
            "lib.api.mcp.tools.files.get_project_access",
            new=AsyncMock(return_value=(MagicMock(), MagicMock())),
        ),
        patch(
            "lib.api.mcp.tools.files.generate_docx",
            new=AsyncMock(return_value=("/tmp/report.docx", "report_comments.docx")),
        ),
        patch(
            "lib.api.mcp.tools.files.aiofiles.open", _make_aiofiles_open_mock(fake_docx)
        ),
    ):
        result = await export_project_docx(project_id=project_id, token=_make_token())

    assert isinstance(result, File)
    assert result._name == "report_comments.docx"
    assert result.data == fake_docx


@pytest.mark.asyncio
async def test_export_project_docx_rejects_a_main_file_that_isnt_word():
    with (
        patch(
            "lib.api.mcp.helpers.resolve_user", new=AsyncMock(return_value=_make_user())
        ),
        patch(
            "lib.api.mcp.tools.files.get_project_access",
            new=AsyncMock(return_value=(MagicMock(), MagicMock())),
        ),
        patch(
            "lib.api.mcp.tools.files.generate_docx",
            new=AsyncMock(
                side_effect=UnsupportedMainFileError("Main file must be a .docx")
            ),
        ),
        pytest.raises(RequestRejected, match="Main file must be a .docx") as raised,
    ):
        await export_project_docx(project_id=str(uuid4()), token=_make_token())
    assert raised.value.log_level == logging.WARNING


@pytest.mark.parametrize(
    "error",
    [
        RevisionNotFoundError("Revision 9 not found"),
        MainFileNotFoundError("No main document"),
        UnsupportedMainFileError("Main file must be a .docx"),
    ],
)
def test_errors_about_the_request_are_rejected_with_their_message(error):
    with pytest.raises(RequestRejected, match=str(error)), rejecting_bad_requests():
        raise error


def test_other_errors_pass_through_unchanged():
    with pytest.raises(ValueError, match="a bug"), rejecting_bad_requests():
        raise ValueError("a bug")


@pytest.mark.asyncio
async def test_export_project_docx_passes_filters_to_service():
    user = _make_user()
    project_id = str(uuid4())

    with (
        patch("lib.api.mcp.helpers.resolve_user", new=AsyncMock(return_value=user)),
        patch(
            "lib.api.mcp.tools.files.get_project_access",
            new=AsyncMock(return_value=(MagicMock(), MagicMock())),
        ),
        patch(
            "lib.api.mcp.tools.files.generate_docx",
            new=AsyncMock(return_value=("/tmp/out.docx", "out_comments.docx")),
        ) as mock_gen,
        patch("lib.api.mcp.tools.files.aiofiles.open", _make_aiofiles_open_mock(b"")),
    ):
        await export_project_docx(
            project_id=project_id,
            workflow_types=[WorkflowRunType.RECOMMENDATION_CHECK],
            severities=[SeverityEnum.HIGH],
            token=_make_token(),
        )

    _, kwargs = mock_gen.call_args
    assert kwargs["workflow_types"] == [WorkflowRunType.RECOMMENDATION_CHECK]
    assert kwargs["severities"] == [SeverityEnum.HIGH]


# --- get_project ---


@pytest.mark.asyncio
async def test_get_project_returns_details():
    user = _make_user()
    expected = json.dumps({"id": "p1", "title": "Test"})

    with (
        patch("lib.api.mcp.helpers.resolve_user", new=AsyncMock(return_value=user)),
        patch(
            "lib.api.mcp.serialization.get_project_summary_json",
            new=AsyncMock(return_value=expected),
        ) as mock_details,
    ):
        result = await get_project(project_id="p1", token=_make_token())

    mock_details.assert_awaited_once_with(
        "p1", user, revision=None, include_document=False
    )
    assert json.loads(result)["title"] == "Test"


# --- list_project_files ---


@pytest.mark.asyncio
async def test_list_project_files_returns_files_with_reference():
    user = _make_user()
    project = MagicMock()
    project.id = uuid4()
    project_id = str(project.id)

    file1 = MagicMock()
    file1.id = uuid4()
    file1.file_name = "paper.pdf"
    file1.file_size = 12345
    file1.file_type = "application/pdf"
    file1.role = FileRole.SUPPORT
    file1.revision = None

    project.current_revision = 1

    ref_id = str(uuid4())
    match = ReferenceFileMatch(
        reference_id=ref_id, file_id=str(file1.id), source=MatchSource.MANUAL_UPLOAD
    )

    with (
        patch("lib.api.mcp.helpers.resolve_user", new=AsyncMock(return_value=user)),
        patch(
            "lib.api.mcp.tools.files.get_project_access",
            new=AsyncMock(return_value=(project, MagicMock())),
        ),
        patch(
            "lib.api.mcp.tools.files.get_project_files_list_items",
            new=AsyncMock(return_value=[file1]),
        ),
        patch(
            "lib.api.mcp.tools.files.get_file_reference_matches",
            new=AsyncMock(return_value=[match]),
        ),
    ):
        raw = await list_project_files(project_id=project_id, token=_make_token())

    data = json.loads(raw)
    assert len(data) == 1
    assert data[0]["file_id"] == str(file1.id)
    assert data[0]["file_name"] == "paper.pdf"
    assert data[0]["file_size"] == 12345
    assert data[0]["file_type"] == "application/pdf"
    assert data[0]["role"] == "support"
    assert data[0]["reference_id"] == ref_id


@pytest.mark.asyncio
async def test_list_project_files_null_reference_when_unmatched():
    user = _make_user()
    project = MagicMock()
    project.id = uuid4()
    project.current_revision = 1

    file1 = MagicMock()
    file1.id = uuid4()
    file1.file_name = "extra.pdf"
    file1.file_size = 500
    file1.file_type = "application/pdf"
    file1.role = "support"
    file1.revision = None

    with (
        patch("lib.api.mcp.helpers.resolve_user", new=AsyncMock(return_value=user)),
        patch(
            "lib.api.mcp.tools.files.get_project_access",
            new=AsyncMock(return_value=(project, MagicMock())),
        ),
        patch(
            "lib.api.mcp.tools.files.get_project_files_list_items",
            new=AsyncMock(return_value=[file1]),
        ),
        patch(
            "lib.api.mcp.tools.files.get_file_reference_matches",
            new=AsyncMock(return_value=[]),
        ),
    ):
        raw = await list_project_files(project_id=str(project.id), token=_make_token())

    data = json.loads(raw)
    assert data[0]["reference_id"] is None


@pytest.mark.asyncio
async def test_list_project_files_returns_empty_list():
    user = _make_user()
    project = MagicMock()
    project.id = uuid4()
    project.current_revision = 1

    with (
        patch("lib.api.mcp.helpers.resolve_user", new=AsyncMock(return_value=user)),
        patch(
            "lib.api.mcp.tools.files.get_project_access",
            new=AsyncMock(return_value=(project, MagicMock())),
        ),
        patch(
            "lib.api.mcp.tools.files.get_project_files_list_items",
            new=AsyncMock(return_value=[]),
        ),
        patch(
            "lib.api.mcp.tools.files.get_file_reference_matches",
            new=AsyncMock(return_value=[]),
        ),
    ):
        raw = await list_project_files(project_id=str(project.id), token=_make_token())

    assert json.loads(raw) == []


# --- remove_reference_file ---


@pytest.mark.asyncio
async def test_remove_reference_file_returns_file_and_unlinked_refs():
    user = _make_user()
    project = MagicMock()
    project.id = uuid4()
    file_id = str(uuid4())
    ref_id = str(uuid4())

    with (
        patch("lib.api.mcp.helpers.resolve_user", new=AsyncMock(return_value=user)),
        patch(
            "lib.api.mcp.tools.files.get_project_access",
            new=AsyncMock(return_value=(project, MagicMock())),
        ),
        patch(
            "lib.api.mcp.tools.files.delete_project_file_with_cleanup",
            new=AsyncMock(return_value=(1, [ref_id])),
        ),
    ):
        raw = await remove_reference_file(
            project_id=str(project.id), file_id=file_id, token=_make_token()
        )

    data = json.loads(raw)
    assert data["file_id"] == file_id
    assert data["removed_from_reference_ids"] == [ref_id]


@pytest.mark.asyncio
async def test_remove_reference_file_raises_when_not_found():
    user = _make_user()
    project = MagicMock()
    project.id = uuid4()
    file_id = str(uuid4())

    with (
        patch("lib.api.mcp.helpers.resolve_user", new=AsyncMock(return_value=user)),
        patch(
            "lib.api.mcp.tools.files.get_project_access",
            new=AsyncMock(return_value=(project, MagicMock())),
        ),
        patch(
            "lib.api.mcp.tools.files.delete_project_file_with_cleanup",
            new=AsyncMock(return_value=(0, [])),
        ),
    ):
        with pytest.raises(RequestRejected, match="not found in project"):
            await remove_reference_file(
                project_id=str(project.id), file_id=file_id, token=_make_token()
            )


@pytest.mark.asyncio
async def test_remove_reference_file_with_no_associations():
    user = _make_user()
    project = MagicMock()
    project.id = uuid4()
    file_id = str(uuid4())

    with (
        patch("lib.api.mcp.helpers.resolve_user", new=AsyncMock(return_value=user)),
        patch(
            "lib.api.mcp.tools.files.get_project_access",
            new=AsyncMock(return_value=(project, MagicMock())),
        ),
        patch(
            "lib.api.mcp.tools.files.delete_project_file_with_cleanup",
            new=AsyncMock(return_value=(1, [])),
        ),
    ):
        raw = await remove_reference_file(
            project_id=str(project.id), file_id=file_id, token=_make_token()
        )

    data = json.loads(raw)
    assert data["removed_from_reference_ids"] == []


# --- build_tus_url ---


def test_build_tus_url_strips_mcp_suffix():
    with patch("lib.api.mcp.helpers.env_config") as mock_cfg:
        mock_cfg.MCP_BASE_URL = "https://app.example.com/mcp"
        result = build_tus_url()
    assert result == "https://app.example.com/tus"


def test_build_tus_url_handles_trailing_slash_after_stripping():
    with patch("lib.api.mcp.helpers.env_config") as mock_cfg:
        mock_cfg.MCP_BASE_URL = "https://app.example.com/mcp"
        result = build_tus_url()
    assert not result.endswith("//tus")
    assert result.endswith("/tus")


# --- get_tus_upload_credentials ---


@pytest.mark.asyncio
async def test_get_tus_upload_credentials_returns_required_fields():
    user = _make_user()
    project = MagicMock()
    project.id = uuid4()
    project_id = str(uuid4())

    with (
        patch("lib.api.mcp.helpers.resolve_user", new=AsyncMock(return_value=user)),
        patch(
            "lib.api.mcp.tools.uploads.get_project_access",
            new=AsyncMock(return_value=(project, MagicMock())),
        ),
        patch("lib.api.mcp.helpers.env_config") as mock_cfg,
    ):
        mock_cfg.MCP_BASE_URL = "https://app.example.com/mcp"
        mock_cfg.AUTH_SECRET = "test-secret"
        raw = await get_tus_upload_credentials(
            project_id=project_id, token=_make_token()
        )

    data = json.loads(raw)
    assert data["tus_url"] == "https://app.example.com/tus"
    assert "bearer_token" in data
    assert data["expires_in_seconds"] == 900
    assert data["required_metadata"]["project_id"] == project_id
    assert data["required_metadata"]["role"] == "support"
    assert data["required_metadata"]["reference_id"] is None
    assert "instructions" in data

    decoded = pyjwt.decode(
        data["bearer_token"],
        "test-secret",
        algorithms=["HS512"],
        issuer="ai-reviewer",
        audience="ai-reviewer-api",
    )
    assert decoded["email"] == user.email
    assert decoded["name"] == user.name


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("role", "stored_role", "keeps_reference"),
    [
        ("support", "support", True),
        # A main document is never linked to a reference.
        ("main", "main", False),
        # An unknown role uploads a supporting file rather than failing.
        ("figure", "support", True),
    ],
)
async def test_get_tus_upload_credentials_resolves_role_and_reference(
    role: str, stored_role: str, keeps_reference: bool
):
    user = _make_user()
    project = MagicMock()
    ref_id = str(uuid4())

    with (
        patch("lib.api.mcp.helpers.resolve_user", new=AsyncMock(return_value=user)),
        patch(
            "lib.api.mcp.tools.uploads.get_project_access",
            new=AsyncMock(return_value=(project, MagicMock())),
        ),
        patch("lib.api.mcp.helpers.env_config") as mock_cfg,
    ):
        mock_cfg.MCP_BASE_URL = "https://app.example.com/mcp"
        mock_cfg.AUTH_SECRET = "test-secret"
        raw = await get_tus_upload_credentials(
            project_id=str(uuid4()), role=role, reference_id=ref_id, token=_make_token()
        )

    metadata = json.loads(raw)["required_metadata"]
    assert metadata["role"] == stored_role
    assert metadata["reference_id"] == (ref_id if keeps_reference else None)


@pytest.mark.asyncio
async def test_get_tus_upload_credentials_bearer_token_expires_in_fifteen_minutes():
    user = _make_user()

    with (
        patch("lib.api.mcp.helpers.resolve_user", new=AsyncMock(return_value=user)),
        patch(
            "lib.api.mcp.tools.uploads.get_project_access",
            new=AsyncMock(return_value=(MagicMock(), MagicMock())),
        ),
        patch("lib.api.mcp.helpers.env_config") as mock_cfg,
    ):
        mock_cfg.MCP_BASE_URL = "https://app.example.com/mcp"
        mock_cfg.AUTH_SECRET = "test-secret"
        raw = await get_tus_upload_credentials(
            project_id=str(uuid4()), token=_make_token()
        )

    data = json.loads(raw)
    decoded = pyjwt.decode(
        data["bearer_token"],
        "test-secret",
        algorithms=["HS512"],
        issuer="ai-reviewer",
        audience="ai-reviewer-api",
    )
    exp = datetime.fromtimestamp(decoded["exp"], tz=UTC)
    iat = datetime.fromtimestamp(decoded["iat"], tz=UTC)

    assert exp - iat >= timedelta(minutes=14)
    assert exp - iat <= timedelta(minutes=15, seconds=5)


# --- create_project without content_markdown (TUS path) ---


@pytest.mark.asyncio
async def test_create_project_without_content_returns_next_step():
    """When content_markdown is omitted, no file is created and next_step is returned."""
    user = _make_user()
    project = MagicMock()
    project.id = uuid4()

    with (
        patch("lib.api.mcp.helpers.resolve_user", new=AsyncMock(return_value=user)),
        patch(
            "lib.api.mcp.tools.projects.create_project_record",
            new=AsyncMock(return_value=project),
        ),
        patch(
            "lib.api.mcp.tools.projects.finalize_file", new=AsyncMock()
        ) as mock_finalize,
    ):
        raw = await create_project(title="Test", ctx=AsyncMock(), token=_make_token())

    data = json.loads(raw)
    assert data["project_id"] == str(project.id)
    assert "file_id" not in data
    assert "next_step" in data
    mock_finalize.assert_not_awaited()


# --- create_revision ---


@pytest.mark.asyncio
async def test_create_revision_with_content_returns_file_id():
    """When content_markdown is provided, the file is created inline."""
    user = _make_user()
    file_record = MagicMock()
    file_record.id = uuid4()

    with (
        patch("lib.api.mcp.helpers.resolve_user", new=AsyncMock(return_value=user)),
        patch(
            "lib.api.mcp.tools.revisions.create_new_revision",
            new=AsyncMock(return_value=(2, [WorkflowRunType.RECOMMENDATION_CHECK])),
        ),
        patch(
            "lib.api.mcp.tools.revisions.finalize_file",
            new=AsyncMock(return_value=file_record),
        ) as mock_finalize,
    ):
        raw = await create_revision(
            project_id=str(uuid4()),
            content_markdown="# Updated doc",
            token=_make_token(),
        )

    data = json.loads(raw)
    assert data["revision"] == 2
    assert data["file_id"] == str(file_record.id)
    assert data["previous_workflow_types"] == ["recommendation_check"]
    # The client passes these names back to run_workflow.
    assert _parse_workflow_types(data["previous_workflow_types"]) == [
        WorkflowRunType.RECOMMENDATION_CHECK
    ]
    # The document lands as the main file of the new revision, not of the old one.
    saved = mock_finalize.await_args.kwargs
    assert (saved["role"], saved["revision"]) == (FileRole.MAIN, 2)
    assert saved["content"] == b"# Updated doc"


@pytest.mark.asyncio
async def test_create_revision_without_content_returns_next_step():
    """When content_markdown is omitted, no file is created and next_step is returned."""
    user = _make_user()

    with (
        patch("lib.api.mcp.helpers.resolve_user", new=AsyncMock(return_value=user)),
        patch(
            "lib.api.mcp.tools.revisions.create_new_revision",
            new=AsyncMock(return_value=(3, [])),
        ),
        patch(
            "lib.api.mcp.tools.revisions.finalize_file", new=AsyncMock()
        ) as mock_finalize,
    ):
        raw = await create_revision(
            project_id=str(uuid4()),
            token=_make_token(),
        )

    data = json.loads(raw)
    assert data["revision"] == 3
    assert "file_id" not in data
    assert "next_step" in data
    mock_finalize.assert_not_awaited()


# --- list_revisions ---


@pytest.mark.asyncio
async def test_list_revisions_returns_all_revisions():
    user = _make_user()
    project = MagicMock()
    project.id = uuid4()
    project.current_revision = 2

    file_rev1 = MagicMock()
    file_rev1.id = uuid4()
    file_rev1.file_name = "v1.pdf"
    file_rev1.revision = 1
    file_rev1.created_at = MagicMock(
        isoformat=MagicMock(return_value="2026-01-01T00:00:00")
    )

    file_rev2 = MagicMock()
    file_rev2.id = uuid4()
    file_rev2.file_name = "v2.pdf"
    file_rev2.revision = 2
    file_rev2.created_at = MagicMock(
        isoformat=MagicMock(return_value="2026-04-10T00:00:00")
    )

    with (
        patch("lib.api.mcp.helpers.resolve_user", new=AsyncMock(return_value=user)),
        patch(
            "lib.api.mcp.tools.revisions.get_project_access",
            new=AsyncMock(return_value=(project, MagicMock())),
        ),
        patch(
            "lib.services.projects.revisions.get_files_by_project_id",
            new=AsyncMock(return_value=[file_rev1, file_rev2]),
        ),
    ):
        raw = await list_revisions(project_id=str(project.id), token=_make_token())

    data = json.loads(raw)
    assert len(data) == 2
    assert data[0]["revision"] == 1
    assert data[0]["is_current"] is False
    assert data[0]["main_file_name"] == "v1.pdf"
    assert data[1]["revision"] == 2
    assert data[1]["is_current"] is True
    assert data[1]["main_file_name"] == "v2.pdf"


# --- get_project with revision ---


@pytest.mark.asyncio
async def test_get_project_with_revision_passes_revision():
    user = _make_user()
    expected = json.dumps({"id": "p1", "title": "Test", "revision": 1})

    with (
        patch("lib.api.mcp.helpers.resolve_user", new=AsyncMock(return_value=user)),
        patch(
            "lib.api.mcp.serialization.get_project_summary_json",
            new=AsyncMock(return_value=expected),
        ) as mock_details,
    ):
        await get_project(project_id="p1", revision=1, token=_make_token())

    mock_details.assert_awaited_once_with(
        "p1", user, revision=1, include_document=False
    )
