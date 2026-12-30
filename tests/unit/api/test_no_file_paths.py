"""No file or run response declares where the server stores a file: paths leak its
folder layout and tie clients to the storage behind them."""

from typing import Any
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

from lib.api.routers import files, project_views, projects, workflows
from lib.models.file import File, FileRole

PATH_FIELDS = {"file_path", "original_file_path"}


def test_no_schema_declares_a_file_path() -> None:
    # Not lib.api.main's app: importing it reconfigures logging for every test.
    app = FastAPI()
    for module in (files, project_views, projects, workflows):
        app.include_router(module.router)
    schemas: dict[str, Any] = app.openapi()["components"]["schemas"]

    leaking = {
        name
        for name, schema in schemas.items()
        if PATH_FIELDS & schema.get("properties", {}).keys()
    }

    assert leaking == set()


def test_the_file_listing_has_the_file_but_not_its_paths() -> None:
    project_id = uuid4()
    file = File(
        id=uuid4(),
        project_id=project_id,
        file_name="main.docx",
        file_path="/app/uploads/abc.docx",
        original_file_path="/app/uploads/abc.doc",
        file_type="application/msword",
        file_size=1,
        content_hash="abc",
        role=FileRole.MAIN,
        created_at="2026-01-01T00:00:00Z",
        markdown="# Main",
        revision=1,
    )
    test_app = FastAPI()
    test_app.include_router(projects.router)
    test_app.dependency_overrides[projects.get_current_user_optional] = lambda: None

    with (
        patch.object(projects, "get_project_access", AsyncMock()),
        patch.object(projects, "get_project_files", AsyncMock(return_value=[file])),
    ):
        response = TestClient(test_app).get(f"/api/project/{project_id}/files")

    [listed] = response.json()
    assert listed["id"] == str(file.id)
    assert listed["markdown"] == "# Main"
    assert not PATH_FIELDS & listed.keys()
    assert "/app/uploads" not in response.text
