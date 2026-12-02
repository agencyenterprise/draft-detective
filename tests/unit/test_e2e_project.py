"""scripts/e2e_project.py: the calls it makes and the flags it reads."""

import importlib.util
import os
from pathlib import Path
from types import ModuleType
from unittest.mock import AsyncMock

import httpx
import jwt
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

    polled = [(c.args, c.kwargs) for c in api["poll_until_complete"].await_args_list]
    assert polled == [
        (("p1", "document_processing"), {"timeout_s": 300}),
        (("p1", "reference_extraction"), {"timeout_s": 300}),
    ]


@pytest.mark.asyncio
async def test_the_id_is_printed_before_a_failed_upload(
    script: ModuleType,
    api: dict[str, AsyncMock],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    main = tmp_path / "draft.md"
    main.write_text("# Draft")
    api["tus_upload_file"].side_effect = RuntimeError("upload failed")

    with pytest.raises(RuntimeError):
        await script.create(main, [], [], wait=False)

    assert "project p1" in capsys.readouterr().out


def test_create_defaults_to_the_upload_steps_workflows(script: ModuleType) -> None:
    args = script.parse_args(
        ["create", "draft.md", "--api", "http://localhost:1", "--email", "a@b.c"]
    )

    assert args.workflows == [
        "document_processing",
        "reference_extraction",
        "document_summarization",
    ]
    assert args.supports == []


def test_empty_workflows_flag_means_none(script: ModuleType) -> None:
    args = script.parse_args(
        ["create", "draft.md", "--workflows", "", "--email", "a@b.c"]
    )

    assert args.workflows == []


def test_api_defaults_to_this_checkouts_instance(
    script: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    port_file, pid_file = tmp_path / "backend.port", tmp_path / "backend.pid"
    port_file.write_text("8437\n")
    pid_file.write_text(f"{os.getpid()}\n")
    monkeypatch.setattr(script, "BACKEND_PORT_FILE", port_file)
    monkeypatch.setattr(script, "BACKEND_PID_FILE", pid_file)

    args = script.parse_args(["delete", "p1", "--email", "a@b.c"])

    assert args.api == "http://localhost:8437"


def test_a_stopped_instance_is_not_the_default(
    script: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # After `down` the port file stays and the PID file goes.
    port_file = tmp_path / "backend.port"
    port_file.write_text("8437\n")
    monkeypatch.setattr(script, "BACKEND_PORT_FILE", port_file)
    monkeypatch.setattr(script, "BACKEND_PID_FILE", tmp_path / "backend.pid")

    assert script.parse_args(["delete", "p1", "--email", "a@b.c"]).api is None


def test_without_an_instance_or_api_it_stops(
    script: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(script, "BACKEND_PORT_FILE", tmp_path / "missing")

    with pytest.raises(SystemExit, match="e2e_instance.sh up"):
        script.main(["delete", "p1", "--email", "a@b.c"])


def test_create_and_delete_need_an_email(script: ModuleType) -> None:
    for argv in (["create", "draft.md"], ["delete", "p1"]):
        with pytest.raises(SystemExit):
            script.parse_args([*argv, "--api", "http://localhost:1"])


def test_configure_acts_as_the_email_even_with_a_token_set(
    script: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(script, "load_dotenv", lambda *_: None)
    monkeypatch.setenv("AUTH_SECRET", "s" * 64)
    monkeypatch.setenv("EVAL_API_AUTH_TOKEN", "someone-else")
    monkeypatch.delenv("EVAL_API_BASE_URL", raising=False)
    monkeypatch.delenv("EVAL_USER_EMAIL", raising=False)

    script.configure("http://localhost:8437", "me@example.com")

    assert script.api_client._get_base_url() == "http://localhost:8437"
    claims = jwt.decode(
        script.api_client._get_auth_token(),
        "s" * 64,
        algorithms=["HS512"],
        audience="ai-reviewer-api",
    )
    assert claims["email"] == "me@example.com"


@pytest.mark.asyncio
async def test_delete_calls_the_project_route(
    script: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.method, request.url.path))
        return httpx.Response(200)

    client = httpx.AsyncClient(
        base_url="http://test", transport=httpx.MockTransport(handler)
    )
    monkeypatch.setattr(script.api_client, "_build_client", lambda: client)

    await script.delete("p1")

    assert seen == [("DELETE", "/api/project/p1")]
