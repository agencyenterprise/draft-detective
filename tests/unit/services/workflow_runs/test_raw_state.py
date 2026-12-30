"""Runs saved before `FileDocument` dropped its paths still hold them."""

import copy
from typing import Any

from lib.services.workflow_runs.raw_state import without_file_paths
from lib.workflows.document_processing.state import DocumentProcessingState


def _old_file(file_id: str) -> dict[str, Any]:
    return {
        "file_id": file_id,
        "file_name": f"{file_id}.docx",
        "file_path": f"/app/uploads/{file_id}.docx",
        "original_file_path": f"/app/uploads/{file_id}.doc",
        "file_type": "application/msword",
        "markdown": f"# {file_id}",
        "markdown_token_count": 1,
    }


def _old_state() -> dict[str, Any]:
    return {
        "type": "document_processing",
        "config": {"type": "document_processing", "project_id": "p"},
        "file": _old_file("main"),
        "supporting_files": [_old_file("source")],
    }


def test_an_old_state_still_loads_and_drops_its_paths() -> None:
    state = DocumentProcessingState(**_old_state())

    assert state.file.file_id == "main"
    assert state.file.markdown == "# main"
    assert "/app/uploads" not in state.model_dump_json()


def test_raw_state_loses_only_the_paths_of_file_records() -> None:
    tool_call = {"name": "read_file", "args": {"file_path": "/main.md"}}
    raw = {**_old_state(), "messages": [{"tool_calls": [tool_call]}]}
    before = copy.deepcopy(raw)

    public = without_file_paths(raw)

    assert "/app/uploads" not in str(public)
    assert public["file"]["file_name"] == "main.docx"
    assert public["supporting_files"][0]["file_id"] == "source"
    assert public["messages"] == raw["messages"]
    assert raw == before
