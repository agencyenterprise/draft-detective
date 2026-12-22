"""Tests for MCP server tool registration and list_workflow_types using FastMCP Client.

Follows the testing best practices from https://gofastmcp.com/servers/testing,
using pytest-asyncio fixtures with the FastMCP Client for in-memory testing.
"""

import json
import uuid
from datetime import datetime
from unittest.mock import AsyncMock, patch

import pytest
import pytest_asyncio
from fastmcp.client import Client
from fastmcp.client.client import CallToolResult
from fastmcp.server.auth import AccessToken
from mcp.server.auth.middleware.auth_context import auth_context_var
from mcp.server.auth.middleware.bearer_auth import AuthenticatedUser
from mcp.types import TextContent

# Patch auth factory before importing the MCP module.
# lib.api.mcp calls create_mcp_auth() at module level, which raises
# RuntimeError in test environments without OAuth credentials.
import lib.api.mcp.auth as _mcp_auth_mod
from lib.models.user import User, UserRole
from lib.workflows.models import WorkflowRunType

_orig_create_mcp_auth = _mcp_auth_mod.create_mcp_auth
_mcp_auth_mod.create_mcp_auth = lambda: None

from lib.api.mcp.server import mcp  # noqa: E402

_mcp_auth_mod.create_mcp_auth = _orig_create_mcp_auth


def _text_of(result: CallToolResult) -> str:
    """Return the text payload of a tool-call result, asserting it is TextContent."""
    first = result.content[0]
    assert isinstance(first, TextContent), (
        f"expected TextContent, got {type(first).__name__}"
    )
    return first.text


EXPECTED_TOOL_NAMES = {
    "list_workflow_types",
    "create_project",
    "run_workflow",
    "get_project",
    "get_project_references",
    "get_workflow_run",
    "list_projects",
    "export_project_docx",
    "list_project_files",
    "remove_reference_file",
    "get_tus_upload_credentials",
    "create_revision",
    "list_revisions",
}


@pytest_asyncio.fixture
async def mcp_client():
    async with Client(transport=mcp) as client:
        yield client


@pytest_asyncio.fixture
async def authed_mcp_client():
    """MCP client with a fake auth token and a mock user, for tools that require auth."""
    fake_token = AccessToken(
        token="fake-test-token",
        client_id="test-client",
        scopes=[],
        claims={"email": "test@example.com", "name": "Test User"},
    )
    mock_user = User(
        id=uuid.uuid4(),
        email="test@example.com",
        name="Test User",
        role=UserRole.USER,
        created_at=datetime.utcnow(),
        last_updated_at=datetime.utcnow(),
        show_experimental_features=False,
    )
    # FastMCP falls back to the SDK's auth context when there is no HTTP request.
    token_reset = auth_context_var.set(AuthenticatedUser(fake_token))
    try:
        with (
            patch(
                "lib.api.mcp.helpers.resolve_user", AsyncMock(return_value=mock_user)
            ),
            # Writes to the database.
            patch("lib.api.mcp.usage._record_call", AsyncMock()),
        ):
            async with Client(transport=mcp) as client:
                yield client
    finally:
        auth_context_var.reset(token_reset)


# --- Tool Registration ---


@pytest.mark.asyncio
async def test_lists_all_expected_tools(mcp_client: Client):
    tools = await mcp_client.list_tools()
    tool_names = {t.name for t in tools}
    assert tool_names == EXPECTED_TOOL_NAMES


@pytest.mark.asyncio
async def test_each_tool_has_description(mcp_client: Client):
    tools = await mcp_client.list_tools()
    for tool in tools:
        assert tool.description, f"Tool '{tool.name}' missing description"


# --- Usage recording ---


@pytest.mark.asyncio
async def test_a_tool_call_is_recorded_and_listing_tools_is_not(
    authed_mcp_client: Client,
):
    with patch("lib.api.mcp.usage._record_call", AsyncMock()) as record:
        await authed_mcp_client.list_tools()
        await authed_mcp_client.call_tool("list_workflow_types", {})

    record.assert_awaited_once_with(mcp, "list_workflow_types")


# --- Tool Annotations ---


@pytest.mark.asyncio
async def test_list_workflow_types_annotations(mcp_client: Client):
    tools = await mcp_client.list_tools()
    tool = next(t for t in tools if t.name == "list_workflow_types")
    assert tool.annotations is not None
    assert tool.annotations.read_only_hint is True
    assert tool.annotations.idempotent_hint is True
    assert tool.annotations.destructive_hint is False
    assert tool.annotations.open_world_hint is False


@pytest.mark.asyncio
async def test_create_project_annotations(mcp_client: Client):
    tools = await mcp_client.list_tools()
    tool = next(t for t in tools if t.name == "create_project")
    assert tool.annotations is not None
    assert tool.annotations.read_only_hint is False
    assert tool.annotations.idempotent_hint is False
    assert tool.annotations.destructive_hint is False


@pytest.mark.asyncio
async def test_run_workflow_annotations(mcp_client: Client):
    tools = await mcp_client.list_tools()
    tool = next(t for t in tools if t.name == "run_workflow")
    assert tool.annotations is not None
    assert tool.annotations.read_only_hint is False
    assert tool.annotations.open_world_hint is True


@pytest.mark.asyncio
async def test_get_project_annotations(mcp_client: Client):
    tools = await mcp_client.list_tools()
    tool = next(t for t in tools if t.name == "get_project")
    assert tool.annotations is not None
    assert tool.annotations.read_only_hint is True
    assert tool.annotations.idempotent_hint is True
    assert tool.annotations.destructive_hint is False


@pytest.mark.asyncio
async def test_list_projects_annotations(mcp_client: Client):
    tools = await mcp_client.list_tools()
    tool = next(t for t in tools if t.name == "list_projects")
    assert tool.annotations is not None
    assert tool.annotations.read_only_hint is True
    assert tool.annotations.idempotent_hint is True
    assert tool.annotations.destructive_hint is False
    assert tool.annotations.open_world_hint is False


@pytest.mark.asyncio
async def test_export_project_docx_annotations(mcp_client: Client):
    tools = await mcp_client.list_tools()
    tool = next(t for t in tools if t.name == "export_project_docx")
    assert tool.annotations is not None
    assert tool.annotations.read_only_hint is True
    assert tool.annotations.idempotent_hint is True
    assert tool.annotations.destructive_hint is False
    assert tool.annotations.open_world_hint is False


@pytest.mark.asyncio
async def test_export_project_docx_schema_has_optional_params(mcp_client: Client):
    tools = await mcp_client.list_tools()
    tool = next(t for t in tools if t.name == "export_project_docx")
    props = tool.input_schema.get("properties", {})
    assert "project_id" in props
    assert "workflow_types" in props
    assert "severities" in props
    required = tool.input_schema.get("required", [])
    assert "project_id" in required
    assert "workflow_types" not in required
    assert "severities" not in required


# --- list_workflow_types via Client ---


@pytest.mark.asyncio
async def test_list_workflow_types_returns_workflow_types_and_categories(
    authed_mcp_client: Client,
):
    result = await authed_mcp_client.call_tool("list_workflow_types", {})
    text = _text_of(result)
    data = json.loads(text)
    assert "workflow_types" in data
    assert "categories" in data
    assert isinstance(data["workflow_types"], list)
    assert isinstance(data["categories"], list)
    assert len(data["workflow_types"]) > 0
    assert len(data["categories"]) > 0


@pytest.mark.asyncio
async def test_list_workflow_types_entry_has_expected_fields(authed_mcp_client: Client):
    result = await authed_mcp_client.call_tool("list_workflow_types", {})
    data = json.loads(_text_of(result))

    expected_workflow_keys = {
        "type",
        "name",
        "description",
        "needs_web_search",
        "is_experimental",
        "is_internal",
        "category",
        "gates",
        "icon",
        "proposes_edits",
    }

    for workflow in data["workflow_types"]:
        assert set(workflow.keys()) == expected_workflow_keys


@pytest.mark.asyncio
async def test_list_workflow_types_category_entry_has_expected_fields(
    authed_mcp_client: Client,
):
    result = await authed_mcp_client.call_tool("list_workflow_types", {})
    data = json.loads(_text_of(result))

    expected_category_keys = {"slug", "label", "workflows"}

    for category in data["categories"]:
        assert set(category.keys()) == expected_category_keys
        assert isinstance(category["workflows"], list)


@pytest.mark.asyncio
async def test_list_workflow_types_entries_have_valid_types(authed_mcp_client: Client):
    result = await authed_mcp_client.call_tool("list_workflow_types", {})
    data = json.loads(_text_of(result))

    valid_types = {t.value for t in WorkflowRunType}
    for workflow in data["workflow_types"]:
        assert workflow["type"] in valid_types, (
            f"Unknown workflow type: {workflow['type']}"
        )


@pytest.mark.asyncio
async def test_list_workflow_types_category_workflows_are_valid_types(
    authed_mcp_client: Client,
):
    result = await authed_mcp_client.call_tool("list_workflow_types", {})
    data = json.loads(_text_of(result))

    valid_types = {t.value for t in WorkflowRunType}
    for category in data["categories"]:
        for wf_type in category["workflows"]:
            assert wf_type in valid_types, (
                f"Unknown workflow type '{wf_type}' in category '{category['slug']}'"
            )
