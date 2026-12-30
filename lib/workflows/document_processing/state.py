"""State definitions for document processing workflow."""

from typing import Literal

from pydantic import Field

from lib.services.files.document import FileDocument, FileDocumentPublic
from lib.workflows.models import BaseWorkflowConfig, BaseWorkflowState, WorkflowRunType


class DocumentProcessingWorkflowConfig(BaseWorkflowConfig):
    """Configuration model for document processing workflow."""

    type: Literal[WorkflowRunType.DOCUMENT_PROCESSING] = Field(
        WorkflowRunType.DOCUMENT_PROCESSING
    )


class DocumentProcessingState(BaseWorkflowState):
    """State for document processing workflow."""

    type: Literal[WorkflowRunType.DOCUMENT_PROCESSING] = Field(
        WorkflowRunType.DOCUMENT_PROCESSING
    )

    config: DocumentProcessingWorkflowConfig
    file: FileDocument
    supporting_files: list[FileDocument] | None = None


class DocumentProcessingStatePublic(BaseWorkflowState):
    """Document processing state as API clients see it, without storage paths."""

    type: Literal[WorkflowRunType.DOCUMENT_PROCESSING] = Field(
        WorkflowRunType.DOCUMENT_PROCESSING
    )

    config: DocumentProcessingWorkflowConfig
    file: FileDocumentPublic
    supporting_files: list[FileDocumentPublic] | None = None

    @classmethod
    def from_state(
        cls, state: DocumentProcessingState
    ) -> "DocumentProcessingStatePublic":
        supporting = state.supporting_files
        return cls(
            type=state.type,
            errors=state.errors,
            config=state.config,
            file=FileDocumentPublic.from_document(state.file),
            supporting_files=None
            if supporting is None
            else [FileDocumentPublic.from_document(f) for f in supporting],
        )
