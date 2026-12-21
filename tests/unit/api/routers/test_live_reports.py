"""The /live-reports endpoints, by live report (its project's id), with the database
and checkpointer stubbed out."""

import uuid
from datetime import UTC, datetime
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from lib.agents import live_report_agent
from lib.api.auth import get_current_user
from lib.api.routers import live_reports
from lib.models.chat_thread import ChatThread, ChatThreadKind
from lib.models.project import AccessLevel
from lib.models.user import User, UserRole
from lib.services.chat.thread_state import ThreadFile
from lib.services.live_reports import LiveReportSummary

USER = User(
    id=uuid.uuid4(),
    email="reviewer@example.com",
    name="Reviewer",
    role=UserRole.USER,
    show_experimental_features=False,
)
PROJECT_ID = uuid.uuid4()
THREAD_ID = uuid.uuid4()


def _thread() -> ChatThread:
    now = datetime.now(UTC)
    return ChatThread(
        id=THREAD_ID,
        user_id=USER.id,
        kind=ChatThreadKind.LIVE_REPORT,
        project_id=PROJECT_ID,
        created_at=now,
        last_updated_at=now,
    )


def _client() -> TestClient:
    app = FastAPI()
    app.include_router(live_reports.router)
    app.dependency_overrides[get_current_user] = lambda: USER
    return TestClient(app, raise_server_exceptions=False)


def _a_live_report(thread: ChatThread | None = None) -> tuple[Any, Any]:
    """The project is a live report, and its latest conversation is ``thread``."""

    return (
        patch.object(live_reports, "live_report", AsyncMock(return_value=MagicMock())),
        patch.object(
            live_reports, "latest_conversation", AsyncMock(return_value=thread)
        ),
    )


def test_the_files_are_listed_by_their_path_in_the_folder() -> None:
    at = "2026-11-20T10:00:00+00:00"
    files = {
        "/live-report/intake.md": ThreadFile(content="# Intake", modified_at=at),
        "/live-report/research/F1.md": ThreadFile(content="# F1", modified_at=at),
    }
    checked, latest = _a_live_report(_thread())
    with (
        checked,
        latest,
        patch.object(
            live_reports, "list_thread_files", AsyncMock(return_value=files)
        ) as listed,
    ):
        response = _client().get(f"/api/live-reports/{PROJECT_ID}/files")

    assert response.status_code == 200
    assert [f["name"] for f in response.json()] == ["intake.md", "research/F1.md"]
    listed.assert_awaited_once_with(
        str(THREAD_ID), "/live-report", reader=live_report_agent.live_report_reader
    )


def test_a_live_report_never_opened_has_no_files_and_no_cost() -> None:
    checked, latest = _a_live_report(None)
    with checked, latest:
        files = _client().get(f"/api/live-reports/{PROJECT_ID}/files")
        cost = _client().get(f"/api/live-reports/{PROJECT_ID}/cost")

    assert files.json() == []
    assert cost.json() is None


def test_a_project_that_isnt_a_live_report_is_not_found() -> None:
    refused = AsyncMock(side_effect=HTTPException(status_code=404))
    with (
        patch.object(live_reports, "live_report", refused),
        patch.object(live_reports, "list_thread_files", AsyncMock()) as listed,
    ):
        response = _client().get(f"/api/live-reports/{PROJECT_ID}/files")

    assert response.status_code == 404
    listed.assert_not_awaited()


def test_the_cost_prices_every_recorded_model_call() -> None:
    record = {"model_name": "gpt-6.1-terra", "input_tokens": 1000, "output_tokens": 100}
    values = {"llm_usage": {"resp_1": record, "resp_2": record}}
    checked, latest = _a_live_report(_thread())
    with (
        checked,
        latest,
        patch.object(
            live_reports,
            "report_usage",
            AsyncMock(return_value=[live_reports.UsageRecord.model_validate(record)]),
        ),
        patch.object(
            live_reports, "load_thread_values", AsyncMock(return_value=values)
        ),
    ):
        response = _client().get(f"/api/live-reports/{PROJECT_ID}/cost")

    cost = response.json()
    assert cost["request_count"] == 3
    assert float(cost["total_cost_usd"]) > 0


def test_the_document_says_where_the_report_stands() -> None:
    checked, latest = _a_live_report()
    with (
        checked,
        latest,
        patch.object(
            live_reports, "read_state", AsyncMock(return_value="reading")
        ) as read,
    ):
        response = _client().get(f"/api/live-reports/{PROJECT_ID}/document")

    assert response.json() == {"state": "reading"}
    read.assert_awaited_once_with(PROJECT_ID)


def test_opening_a_live_report_opens_its_conversation_with_write_access() -> None:
    project = MagicMock()
    with (
        patch.object(
            live_reports, "live_report", AsyncMock(return_value=project)
        ) as checked,
        patch.object(
            live_reports, "open_conversation", AsyncMock(return_value=_thread())
        ) as opened,
    ):
        response = _client().post(f"/api/live-reports/{PROJECT_ID}/conversation")

    assert response.status_code == 200
    assert response.json()["id"] == str(THREAD_ID)
    checked.assert_awaited_once_with(PROJECT_ID, USER, AccessLevel.WRITE)
    opened.assert_awaited_once_with(project, USER)


def test_the_list_passes_its_search_and_page_on() -> None:
    summary = LiveReportSummary(
        id=PROJECT_ID,
        title="report.docx",
        last_updated_at=datetime.now(UTC),
        is_running=True,
    )
    with patch.object(
        live_reports, "list_live_reports", AsyncMock(return_value=[summary])
    ) as listed:
        response = _client().get(
            "/api/live-reports",
            params={
                "search": "cern",
                "limit": 20,
                "after_updated_at": "2026-11-30T10:00:00+00:00",
                "after_id": str(PROJECT_ID),
            },
        )
        half_cursor = _client().get(
            "/api/live-reports", params={"after_id": str(PROJECT_ID)}
        )

    assert response.json()[0]["id"] == str(PROJECT_ID)
    assert listed.await_args is not None
    kwargs = listed.await_args.kwargs
    assert (kwargs["search"], kwargs["limit"], kwargs["after"].id) == (
        "cern",
        20,
        PROJECT_ID,
    )
    assert half_cursor.status_code == 422
