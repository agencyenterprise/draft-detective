"""Clients get a run's state without the server's file paths, while the stored
state, which later nodes open files from, keeps them."""

import copy
import json
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from lib.models.workflow_run import (
    WorkflowRun,
    WorkflowRunStatus,
    WorkflowRunType,
)
from lib.services.files.document import FileDocument
from lib.services.projects.service import strip_converted_markdown
from lib.services.workflow_runs.public_state import without_file_paths
from lib.services.workflow_runs.service import (
    WorkflowRunDetail,
    build_workflow_run_detail,
)
from lib.workflows.document_processing.state import (
    DocumentProcessingState,
    DocumentProcessingWorkflowConfig,
)


def _document(file_id: str) -> FileDocument:
    return FileDocument(
        file_id=file_id,
        file_name=f"{file_id}.docx",
        file_path=f"/app/uploads/{file_id}.docx",
        original_file_path=f"/app/uploads/{file_id}.doc",
        file_type="application/msword",
        markdown=f"# {file_id}",
        markdown_token_count=1,
    )


def _state() -> DocumentProcessingState:
    return DocumentProcessingState(
        type=WorkflowRunType.DOCUMENT_PROCESSING,
        config=DocumentProcessingWorkflowConfig(
            type=WorkflowRunType.DOCUMENT_PROCESSING, project_id="project"
        ),
        file=_document("main"),
        supporting_files=[_document("source")],
    )


async def _detail() -> WorkflowRunDetail:
    run = WorkflowRun(
        id=uuid4(),
        project_id=uuid4(),
        type=WorkflowRunType.DOCUMENT_PROCESSING,
        status=WorkflowRunStatus.COMPLETED,
        langgraph_thread_id="thread",
        created_at=datetime.now(UTC),
        last_updated_at=datetime.now(UTC),
        state_json=_state().model_dump(mode="json"),
    )
    return await build_workflow_run_detail(run)


def test_a_run_response_has_the_documents_but_not_their_paths() -> None:
    app = FastAPI()

    @app.get("/run", response_model=WorkflowRunDetail)
    async def read_run() -> WorkflowRunDetail:
        return await _detail()

    response = TestClient(app).get("/run")

    state = response.json()["state"]
    assert state["type"] == "document_processing"
    assert state["file"] == {
        "file_id": "main",
        "file_name": "main.docx",
        "file_type": "application/msword",
        "markdown": "# main",
        "markdown_token_count": 1,
    }
    assert [f["file_id"] for f in state["supporting_files"]] == ["source"]
    assert "/app/uploads" not in response.text


@pytest.mark.asyncio
async def test_the_mcp_dump_has_no_paths_once_the_markdown_is_blanked() -> None:
    detail = await _detail()
    strip_converted_markdown([detail])

    dumped = detail.model_dump_json()

    assert json.loads(dumped)["state"]["file"]["markdown"] is None
    assert "file_path" not in dumped


def test_the_stored_state_keeps_the_paths() -> None:
    stored = _state().model_dump(mode="json")

    assert stored["file"]["file_path"] == "/app/uploads/main.docx"


def test_raw_state_loses_only_the_paths_of_file_records() -> None:
    tool_call = {"name": "read_file", "args": {"file_path": "/main.md"}}
    raw = {
        **_state().model_dump(mode="json"),
        "messages": [{"tool_calls": [tool_call]}],
    }
    before = copy.deepcopy(raw)

    public = without_file_paths(raw)

    assert "/app/uploads" not in json.dumps(public)
    assert public["file"]["file_name"] == "main.docx"
    assert public["messages"] == raw["messages"]
    assert raw == before
