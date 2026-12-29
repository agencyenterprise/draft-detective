"""
Factory for creating workflow-specific configs from base config.
"""

from lib.models.project import Project
from lib.workflows.models import WorkflowRunType
from lib.workflows.registry import get_config_type
from lib.workflows.workflow_types import WorkflowConfig


def create_workflow_config(
    project: Project,
    workflow_type: WorkflowRunType,
    model: str | None = None,
) -> WorkflowConfig:
    """
    Create a workflow-specific config from the given parameters.

    Fills the fields every config shares (project, model, publication_date)
    and validates them against the workflow's config type.

    Args:
        project: The project to create the config for
        workflow_type: The type of workflow to create config for
        model: Optional model override for every agent in the run

    Returns:
        A workflow-specific config instance

    Raises:
        ValueError: If required fields are missing for the workflow type
    """
    config_type = get_config_type(workflow_type)

    common_fields = {
        "type": workflow_type,
        "project_id": str(project.id),
        "model": model,
        "publication_date": (
            project.publication_date.isoformat() if project.publication_date else None
        ),
    }

    try:
        return config_type.model_validate(common_fields)  # type: ignore
    except Exception as e:
        raise ValueError(
            f"Failed to create config for workflow type {workflow_type}: {e}"
        ) from e
