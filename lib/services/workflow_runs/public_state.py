"""A run's state as clients may see it: without the server's file paths.

The stored state keeps them, since later nodes and re-runs open the files.
"""

from typing import Any

from lib.workflows.document_processing.state import (
    DocumentProcessingState,
    DocumentProcessingStatePublic,
)
from lib.workflows.workflow_types import WorkflowState, WorkflowStatePublic

_PATH_KEYS = frozenset({"file_path", "original_file_path"})


def to_public_state(state: WorkflowState) -> WorkflowStatePublic:
    if isinstance(state, DocumentProcessingState):
        return DocumentProcessingStatePublic.from_state(state)
    return state


def without_file_paths(value: Any) -> Any:
    """A copy of raw state JSON whose file records carry no storage paths.

    Raw state may predate the current models, so file records are told by their
    shape: a `file_path` next to a `file_name`. A lone `file_path` is left
    alone, because agents' tool calls take one that names a virtual file.
    """
    if isinstance(value, dict):
        is_file_record = "file_path" in value and "file_name" in value
        return {
            key: without_file_paths(item)
            for key, item in value.items()
            if not (is_file_record and key in _PATH_KEYS)
        }
    if isinstance(value, list):
        return [without_file_paths(item) for item in value]
    return value
