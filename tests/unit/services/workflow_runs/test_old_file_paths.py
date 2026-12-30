"""Runs saved before `FileDocument` dropped its paths still hold them."""

from typing import Any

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
