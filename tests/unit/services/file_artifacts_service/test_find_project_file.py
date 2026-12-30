"""``find_project_file`` opens only a file the run may read under the given roles."""

import uuid

import pytest

from lib.models.file import FileRole
from lib.services.file_artifacts_service.file_artifacts_service import (
    FileArtifactsService,
)
from tests.unit.services.files.fake_file_query import file_row, patched_file_query

MODULE = "lib.services.file_artifacts_service.file_artifacts_service"
PROJECT_ID = uuid.uuid4()


@pytest.mark.asyncio
async def test_finds_only_the_projects_file_with_the_role_and_revision() -> None:
    shared = file_row(PROJECT_ID, FileRole.SUPPORT, revision=None)
    main = file_row(PROJECT_ID, FileRole.MAIN, revision=2)
    earlier = file_row(PROJECT_ID, FileRole.SUPPORT, revision=1)
    theirs = file_row(uuid.uuid4(), FileRole.SUPPORT, revision=None)
    service = FileArtifactsService(project_id=str(PROJECT_ID), revision=2)

    with patched_file_query([shared, main, earlier, theirs], MODULE):
        assert (
            await service.find_project_file(str(shared.id), [FileRole.SUPPORT])
            is shared
        )
        for refused in (main.id, earlier.id, theirs.id, uuid.uuid4(), "not-an-id"):
            found = await service.find_project_file(str(refused), [FileRole.SUPPORT])
            assert found is None
