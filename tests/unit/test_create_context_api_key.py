"""Unit tests for which OpenAI API key a workflow run uses."""

from unittest.mock import MagicMock, patch

import pytest

from lib.services.file_artifacts_service.file_artifacts_service_type import (
    FileArtifactsServiceType,
)
from lib.workflows.context import ContextSchema
from lib.workflows.runner import create_context


def _create_context(
    user_key: str | None, server_key: str | None, requires_key: bool = True
) -> ContextSchema:
    config = MagicMock(project_id="test-project", model=None)
    config.requires_api_key.return_value = requires_key
    with (
        patch("lib.workflows.runner.get_user_decrypted_api_key", return_value=user_key),
        patch("lib.workflows.runner.env_config.OPENAI_API_KEY", server_key),
        patch("lib.workflows.runner.VectorStoreService", return_value=None),
        patch(
            "lib.workflows.runner.FileArtifactsService",
            return_value=MagicMock(spec=FileArtifactsServiceType),
        ),
    ):
        return create_context(config, revision=1, user=MagicMock())


@pytest.mark.parametrize(
    ("user_key", "server_key", "expected"),
    [
        ("sk-user", "sk-server", "sk-user"),
        ("sk-user", None, "sk-user"),
        (None, "sk-server", "sk-server"),
    ],
)
def test_the_users_key_wins_over_the_servers(
    user_key: str | None, server_key: str | None, expected: str
) -> None:
    assert _create_context(user_key, server_key).openai_api_key == expected


def test_a_run_that_needs_a_key_fails_without_one() -> None:
    with pytest.raises(ValueError, match="No OpenAI API key specified"):
        _create_context(None, None)


def test_a_run_that_needs_no_key_starts_without_one() -> None:
    assert _create_context(None, None, requires_key=False).openai_api_key is None
