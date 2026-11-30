"""scripts/e2e_project.py: the calls it makes and the flags it reads."""

import importlib.util
from pathlib import Path
from types import ModuleType
from unittest.mock import AsyncMock

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "e2e_project.py"


def load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("e2e_project", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def script() -> ModuleType:
    return load_script()


@pytest.fixture
def api(script: ModuleType, monkeypatch: pytest.MonkeyPatch) -> dict[str, AsyncMock]:
    calls = {
        "create_project": AsyncMock(return_value="p1"),
        "tus_upload_file": AsyncMock(),
        "start_workflow_types": AsyncMock(),
        "poll_until_complete": AsyncMock(),
    }
    for name, mock in calls.items():
        monkeypatch.setattr(script.api_client, name, mock)
    return calls


@pytest.mark.asyncio
async def test_create_uploads_main_then_supports_then_starts_workflows(
    script: ModuleType, api: dict[str, AsyncMock], tmp_path: Path
) -> None:
    main, support = tmp_path / "draft.md", tmp_path / "ref.pdf"
    main.write_text("# Draft")
    support.write_bytes(b"%PDF")

    project_id = await script.create(
        main, [support], ["document_processing"], wait=False
    )

    assert project_id == "p1"
    api["create_project"].assert_awaited_once_with(title="draft.md")
    uploads = [c.args for c in api["tus_upload_file"].await_args_list]
    assert uploads == [
        ("p1", "draft.md", b"# Draft", "main"),
        ("p1", "ref.pdf", b"%PDF", "support"),
    ]
    api["start_workflow_types"].assert_awaited_once_with("p1", ["document_processing"])
    api["poll_until_complete"].assert_not_awaited()


@pytest.mark.asyncio
async def test_create_without_workflows_starts_none(
    script: ModuleType, api: dict[str, AsyncMock], tmp_path: Path
) -> None:
    main = tmp_path / "draft.md"
    main.write_text("# Draft")

    await script.create(main, [], [], wait=True)

    api["start_workflow_types"].assert_not_awaited()
    api["poll_until_complete"].assert_not_awaited()


@pytest.mark.asyncio
async def test_wait_polls_each_started_workflow(
    script: ModuleType, api: dict[str, AsyncMock], tmp_path: Path
) -> None:
    main = tmp_path / "draft.md"
    main.write_text("# Draft")

    await script.create(
        main, [], ["document_processing", "reference_extraction"], wait=True
    )

    polled = [c.args for c in api["poll_until_complete"].await_args_list]
    assert polled == [("p1", "document_processing"), ("p1", "reference_extraction")]


def test_create_defaults_to_the_upload_steps_workflows(script: ModuleType) -> None:
    args = script.parse_args(["create", "draft.md", "--api", "http://localhost:1"])

    assert args.workflows == [
        "document_processing",
        "reference_extraction",
        "document_summarization",
    ]
    assert args.supports == []


def test_empty_workflows_flag_means_none(script: ModuleType) -> None:
    args = script.parse_args(["create", "draft.md", "--workflows", ""])

    assert args.workflows == []


def test_api_defaults_to_this_checkouts_instance(
    script: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    port_file = tmp_path / "backend.port"
    port_file.write_text("8437\n")
    monkeypatch.setattr(script, "BACKEND_PORT_FILE", port_file)

    assert script.parse_args(["delete", "p1"]).api == "http://localhost:8437"


def test_without_an_instance_or_api_it_stops(
    script: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(script, "BACKEND_PORT_FILE", tmp_path / "missing")

    with pytest.raises(SystemExit, match="e2e_instance.sh up"):
        script.main(["delete", "p1"])
