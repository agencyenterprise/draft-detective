"""The chat endpoints, with the model, checkpointer and database stubbed out.

What is pinned: who gets past the door, what the picker and slash-command menu
are fed, that a turn streams as server-sent events built from the agent's
events, that history and files come from the checkpointer, that deleting a
thread deletes its checkpoints, that a title lands on the thread, and how
attachment extraction fails.
"""

import io
import uuid
import zipfile
from collections.abc import AsyncIterator, Iterator
from datetime import UTC, datetime
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from docx import Document
from fastapi import FastAPI
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, HumanMessage
from starlette.datastructures import UploadFile

from lib.agents import chat_agent as chat_agent_module
from lib.agents import live_report_agent
from lib.api.auth import get_current_user
from lib.api.routers import chat
from lib.models.chat_thread import ChatThread, ChatThreadKind
from lib.models.user import User, UserRole
from lib.services.chat.history import ChatAttachment
from lib.services.converters import archive_limits
from lib.services.live_report_projects import DocumentNotReady

USER = User(
    id=uuid.uuid4(),
    email="reviewer@example.com",
    name="Reviewer",
    role=UserRole.USER,
    show_experimental_features=False,
)
THREAD_ID = uuid.uuid4()
PROJECT_ID = uuid.uuid4()


def _thread(title: str | None = None) -> ChatThread:
    now = datetime.now(UTC)
    return ChatThread(
        id=THREAD_ID, user_id=USER.id, title=title, created_at=now, last_updated_at=now
    )


def _client(authenticated: bool = True) -> TestClient:
    app = FastAPI()
    app.include_router(chat.router)
    if authenticated:
        app.dependency_overrides[get_current_user] = lambda: USER
    return TestClient(app, raise_server_exceptions=False)


def _frames(body: str) -> list[str]:
    return [frame for frame in body.split("\n\n") if frame]


def _turn(events: list[dict[str, Any]], calls: list[dict[str, Any]]):
    """A stand-in for ``run_chat_turn``: records its arguments, replays events."""

    async def run_chat_turn(**kwargs: Any) -> AsyncIterator[dict[str, Any]]:
        calls.append(kwargs)
        for event in events:
            yield event

    return run_chat_turn


class TestGuard:
    def test_anonymous_requests_are_refused(self) -> None:
        client = _client(authenticated=False)
        assert client.get("/api/chat/models").status_code == 401
        assert client.get("/api/chat/skills").status_code == 401
        assert client.get(f"/api/chat/threads/{THREAD_ID}/messages").status_code == 401
        assert (
            client.post(
                f"/api/chat/threads/{THREAD_ID}/stream", json={"message": "hi"}
            ).status_code
            == 401
        )


class TestCatalogues:
    def test_models_come_from_the_allowlist_with_one_default(self) -> None:
        rows = _client().get("/api/chat/models").json()
        assert [row["id"] for row in rows] == [
            o.id for o in chat_agent_module.CHAT_MODELS
        ]
        assert [row["is_default"] for row in rows].count(True) == 1
        assert rows[0]["id"] == chat_agent_module.DEFAULT_CHAT_MODEL.name

    def test_skills_leave_out_the_excluded_ones(self) -> None:
        names = {row["name"] for row in _client().get("/api/chat/skills").json()}
        assert "reference-validation" in names
        assert "voice-and-tone" in names
        assert names.isdisjoint(chat_agent_module.EXCLUDED_CHAT_SKILLS)


@pytest.fixture
def claims() -> Iterator[AsyncMock]:
    """The thread's claim, free unless a test takes it (``turn_claims``)."""

    claim = AsyncMock(return_value=datetime.now(UTC))
    with (
        patch.object(chat.turn_claims, "claim", claim),
        patch.object(chat.turn_claims, "keep", AsyncMock(return_value=True)),
        patch.object(chat.turn_claims, "release", AsyncMock()),
    ):
        yield claim


@pytest.mark.usefixtures("claims")
class TestStream:
    EVENTS: list[dict[str, Any]] = [
        {"t": "reasoning", "v": "hm"},
        {
            "t": "tool",
            "id": "c1",
            "name": "read_file",
            "args": {"file_path": "/attachments/a.md"},
        },
        {"t": "tool_result", "id": "c1", "result": "text"},
        {"t": "text", "v": "Done."},
    ]

    def test_a_turn_streams_the_agent_events(self) -> None:
        calls: list[dict[str, Any]] = []
        with (
            patch.object(
                chat.chat_thread_service,
                "touch_thread",
                AsyncMock(return_value=_thread()),
            ) as touch,
            patch.object(chat, "run_chat_turn", _turn(self.EVENTS, calls)),
        ):
            response = _client().post(
                f"/api/chat/threads/{THREAD_ID}/stream",
                json={
                    "model": "gpt-6-luna",
                    "message": "Check the methods.",
                    "message_id": "page-id-1",
                    "attachments": [{"name": "a.pdf", "text": "body"}],
                },
            )

        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        assert [frame.split("\n")[0][:30] for frame in _frames(response.text)] == [
            'data: {"t": "reasoning", "v": ',
            'data: {"t": "tool", "id": "c1"',
            'data: {"t": "tool_result", "id',
            'data: {"t": "text", "v": "Done',
        ]

        touch.assert_awaited_once()
        (call,) = calls
        assert call["thread_id"] == str(THREAD_ID)
        assert call["user_id"] == str(USER.id)
        assert call["model"].name == "gpt-6-luna"
        assert call["api_key"] is None
        assert call["text"] == "Check the methods."
        assert call["message_id"] == "page-id-1"
        assert [(a.name, a.text) for a in call["attachments"]] == [("a.pdf", "body")]

    def test_an_unknown_model_falls_back_to_the_default(self) -> None:
        calls: list[dict[str, Any]] = []
        with (
            patch.object(
                chat.chat_thread_service,
                "touch_thread",
                AsyncMock(return_value=_thread()),
            ),
            patch.object(chat, "run_chat_turn", _turn([], calls)),
        ):
            _client().post(
                f"/api/chat/threads/{THREAD_ID}/stream",
                json={"model": "gpt-4.1", "message": "hi"},
            )
        assert calls[0]["model"] == chat_agent_module.DEFAULT_CHAT_MODEL

    def test_an_empty_turn_is_rejected_before_touching_anything(self) -> None:
        with patch.object(
            chat.chat_thread_service, "touch_thread", AsyncMock()
        ) as touch:
            response = _client().post(
                f"/api/chat/threads/{THREAD_ID}/stream", json={"message": "   "}
            )
        assert response.status_code == 422
        touch.assert_not_awaited()

    def test_an_attachment_alone_is_a_valid_turn(self) -> None:
        calls: list[dict[str, Any]] = []
        with (
            patch.object(
                chat.chat_thread_service,
                "touch_thread",
                AsyncMock(return_value=_thread()),
            ),
            patch.object(chat, "run_chat_turn", _turn([], calls)),
        ):
            response = _client().post(
                f"/api/chat/threads/{THREAD_ID}/stream",
                json={"attachments": [{"name": "a.pdf", "text": "body"}]},
            )
        assert response.status_code == 200 and calls[0]["text"] == ""

    def test_a_failure_mid_turn_ends_the_stream_with_an_error_event(self) -> None:
        async def failing(**kwargs: Any) -> AsyncIterator[dict[str, Any]]:
            yield {"t": "text", "v": "part"}
            raise RuntimeError("rate limited")

        with (
            patch.object(
                chat.chat_thread_service,
                "touch_thread",
                AsyncMock(return_value=_thread()),
            ),
            patch.object(chat, "run_chat_turn", failing),
        ):
            response = _client().post(
                f"/api/chat/threads/{THREAD_ID}/stream", json={"message": "hi"}
            )
        assert response.status_code == 200
        assert _frames(response.text)[-1] == 'data: {"t": "error", "v": "rate limited"}'

    def test_a_second_turn_on_a_running_thread_is_refused(
        self, claims: AsyncMock
    ) -> None:
        claims.return_value = None
        calls: list[dict[str, Any]] = []
        with (
            patch.object(
                chat.chat_thread_service,
                "touch_thread",
                AsyncMock(return_value=_thread()),
            ),
            patch.object(chat, "run_chat_turn", _turn(self.EVENTS, calls)),
        ):
            response = _client().post(
                f"/api/chat/threads/{THREAD_ID}/stream", json={"message": "hi"}
            )
        assert response.status_code == 409
        assert response.json()["detail"] == chat.STILL_ANSWERING


class TestRunningTurn:
    def test_the_thread_says_whether_a_turn_runs(self) -> None:
        running = _thread()
        running.turn_started_at = running.turn_seen_at = datetime.now(UTC)
        with patch.object(
            chat.chat_thread_service, "get_thread", AsyncMock(return_value=running)
        ):
            response = _client().get(f"/api/chat/threads/{THREAD_ID}")
        assert response.status_code == 200 and response.json()["is_running"] is True

    def test_cancel_asks_the_running_turn_to_stop(self) -> None:
        with (
            patch.object(
                chat.chat_thread_service,
                "get_thread",
                AsyncMock(return_value=_thread()),
            ) as owned,
            patch.object(
                chat.turn_claims, "request_cancel", AsyncMock(return_value=True)
            ) as cancel,
        ):
            response = _client().post(f"/api/chat/threads/{THREAD_ID}/cancel")
        assert response.status_code == 204
        owned.assert_awaited_once()
        cancel.assert_awaited_once_with(THREAD_ID)


class TestHistory:
    def test_messages_come_from_the_checkpointer_in_ui_shape(self) -> None:
        stored = [
            HumanMessage(
                content="hi\n\n[Attached ...]",
                id="h1",
                additional_kwargs={"user_text": "hi", "attachments": []},
            ),
            AIMessage(content=[{"type": "text", "text": "hello"}], id="a1"),
        ]
        with (
            patch.object(
                chat.chat_thread_service,
                "get_thread",
                AsyncMock(return_value=_thread()),
            ),
            patch.object(
                chat, "load_thread_messages", AsyncMock(return_value=stored)
            ) as load,
        ):
            response = _client().get(f"/api/chat/threads/{THREAD_ID}/messages")

        assert response.status_code == 200
        assert response.json() == [
            {
                "id": "h1",
                "type": "human",
                "content": "hi",
                "additional_kwargs": {"attachments": []},
            },
            {
                "id": "a1",
                "type": "ai",
                "content": [{"type": "text", "text": "hello"}],
                "tool_calls": [],
            },
        ]
        load.assert_awaited_once_with(
            str(THREAD_ID), reader=chat_agent_module.chat_reader
        )

    def test_only_attachments_are_served(self) -> None:
        """The same filesystem holds the mounted skills; those are not the page's to read."""
        with (
            patch.object(
                chat.chat_thread_service,
                "get_thread",
                AsyncMock(return_value=_thread()),
            ),
            patch.object(
                chat, "read_thread_file", AsyncMock(return_value="secret")
            ) as read,
        ):
            for path in (
                "/skills/issues/SKILL.md",
                "/report.md",
                "attachments/a.md",
                "/attachmentsX/a.md",
            ):
                assert (
                    _client()
                    .get(f"/api/chat/threads/{THREAD_ID}/files", params={"path": path})
                    .status_code
                    == 404
                )
        read.assert_not_awaited()

    def test_a_thread_file_is_served_or_404(self) -> None:
        with (
            patch.object(
                chat.chat_thread_service,
                "get_thread",
                AsyncMock(return_value=_thread()),
            ),
            patch.object(
                chat, "read_thread_file", AsyncMock(side_effect=["one\ntwo", None])
            ),
        ):
            found = _client().get(
                f"/api/chat/threads/{THREAD_ID}/files",
                params={"path": "/attachments/a.md"},
            )
            missing = _client().get(
                f"/api/chat/threads/{THREAD_ID}/files", params={"path": "/nope"}
            )
        assert found.status_code == 200
        assert found.json() == {"path": "/attachments/a.md", "content": "one\ntwo"}
        assert missing.status_code == 404

    def test_deleting_a_thread_deletes_its_checkpoints(self) -> None:
        with (
            patch.object(
                chat.chat_thread_service,
                "get_thread",
                AsyncMock(return_value=_thread()),
            ),
            patch.object(
                chat.chat_thread_service, "delete_thread", AsyncMock()
            ) as delete_row,
            patch.object(chat, "delete_thread_state", AsyncMock()) as delete_state,
        ):
            response = _client().delete(f"/api/chat/threads/{THREAD_ID}")
        assert response.status_code == 204
        delete_row.assert_awaited_once()
        delete_state.assert_awaited_once_with(str(THREAD_ID))


class TestTitle:
    def test_the_generated_title_is_stored_on_the_thread(self) -> None:
        with (
            patch.object(
                chat.chat_thread_service,
                "get_thread",
                AsyncMock(return_value=_thread()),
            ),
            patch.object(
                chat, "generate_title", AsyncMock(return_value="Citation check")
            ),
            patch.object(
                chat.chat_thread_service,
                "rename_thread",
                AsyncMock(return_value=_thread(title="Citation check")),
            ) as rename,
        ):
            response = _client().post(
                f"/api/chat/threads/{THREAD_ID}/title",
                json={"messages": [{"role": "user", "content": "check my citations"}]},
            )
        assert response.status_code == 200
        assert response.json()["title"] == "Citation check"
        assert rename.call_args.kwargs["title"] == "Citation check"

    def test_a_titled_thread_keeps_its_title(self) -> None:
        """assistant-ui can ask twice around the first run; the second ask is a no-op."""
        with (
            patch.object(
                chat.chat_thread_service,
                "get_thread",
                AsyncMock(return_value=_thread(title="Kept")),
            ),
            patch.object(chat, "generate_title", AsyncMock()) as generate,
            patch.object(
                chat.chat_thread_service, "rename_thread", AsyncMock()
            ) as rename,
        ):
            response = _client().post(
                f"/api/chat/threads/{THREAD_ID}/title",
                json={"messages": [{"role": "user", "content": "hi"}]},
            )
        assert response.status_code == 200 and response.json()["title"] == "Kept"
        generate.assert_not_awaited()
        rename.assert_not_awaited()


class TestExtract:
    def test_a_docx_comes_back_as_markdown(self) -> None:
        document = Document()
        document.add_heading("Findings", level=1)
        document.add_paragraph("The effect was small.")
        buffer = io.BytesIO()
        document.save(buffer)

        response = _client().post(
            "/api/chat/extract", files={"file": ("draft.docx", buffer.getvalue())}
        )
        assert response.status_code == 200
        assert "Findings" in response.json()["text"]
        assert "The effect was small." in response.json()["text"]

    def test_other_types_are_refused(self) -> None:
        response = _client().post(
            "/api/chat/extract", files={"file": ("notes.txt", b"hello")}
        )
        assert response.status_code == 415

    def test_an_empty_document_is_reported(self) -> None:
        buffer = io.BytesIO()
        Document().save(buffer)
        response = _client().post(
            "/api/chat/extract", files={"file": ("blank.docx", buffer.getvalue())}
        )
        assert response.status_code == 422

    def test_a_zip_that_is_not_a_word_document_is_reported(self) -> None:
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as package:
            package.writestr("note.txt", "hello")
        response = _client().post(
            "/api/chat/extract", files={"file": ("notes.docx", buffer.getvalue())}
        )
        assert response.status_code == 422

    def test_a_document_past_the_cap_is_refused_unread(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(chat, "MAX_ATTACHMENT_BYTES", 1024)
        read_sizes: list[int] = []
        read = UploadFile.read

        async def recording_read(self: UploadFile, size: int = -1) -> bytes:
            read_sizes.append(size)
            return await read(self, size)

        monkeypatch.setattr(UploadFile, "read", recording_read)
        with patch.object(chat, "extract_markdown", AsyncMock(return_value="x")) as ex:
            response = _client().post(
                "/api/chat/extract", files={"file": ("big.docx", b"x" * 10_000)}
            )
        assert response.status_code == 413
        ex.assert_not_awaited()
        assert read_sizes == [1025]

    def test_a_document_at_the_cap_is_converted(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(chat, "MAX_ATTACHMENT_BYTES", 1024)
        with patch.object(chat, "extract_markdown", AsyncMock(return_value="x")) as ex:
            response = _client().post(
                "/api/chat/extract", files={"file": ("ok.docx", b"x" * 1024)}
            )
        assert response.status_code == 200
        assert ex.await_args is not None
        assert len(ex.await_args.args[1]) == 1024

    def test_a_document_expanding_past_the_limit_is_refused(self) -> None:
        document = Document()
        document.add_paragraph("x " * 200_000)
        buffer = io.BytesIO()
        document.save(buffer)
        with patch.object(archive_limits, "MAX_XML_BYTES", 1024 * 1024):
            response = _client().post(
                "/api/chat/extract", files={"file": ("bomb.docx", buffer.getvalue())}
            )
        assert response.status_code == 413


@pytest.mark.usefixtures("claims")
class TestThreadKinds:
    """A live report is a chat thread of another kind, served by its own agent."""

    def _live_thread(self) -> ChatThread:
        thread = _thread()
        thread.kind = ChatThreadKind.LIVE_REPORT
        thread.project_id = PROJECT_ID
        return thread

    def test_a_live_report_turn_runs_its_own_agent(self) -> None:
        calls: list[dict[str, Any]] = []
        with (
            patch.object(
                chat.chat_thread_service,
                "touch_thread",
                AsyncMock(return_value=self._live_thread()),
            ),
            patch.object(chat, "run_chat_turn", _turn([], calls)),
            patch.object(
                chat,
                "load_thread_messages",
                AsyncMock(return_value=[HumanMessage("go")]),
            ),
        ):
            _client().post(
                f"/api/chat/threads/{THREAD_ID}/stream", json={"message": "go"}
            )
        (call,) = calls
        assert call["build_agent"].func is live_report_agent.build_live_report_agent
        assert call["build_input"] is live_report_agent.build_live_report_input
        assert call["model"] == live_report_agent.LIVE_REPORT_DEFAULT_MODEL

    def test_a_live_report_is_read_through_its_own_agent(self) -> None:
        with (
            patch.object(
                chat.chat_thread_service,
                "get_thread",
                AsyncMock(return_value=self._live_thread()),
            ),
            patch.object(
                chat, "load_thread_messages", AsyncMock(return_value=[])
            ) as load,
        ):
            _client().get(f"/api/chat/threads/{THREAD_ID}/messages")
        load.assert_awaited_once_with(
            str(THREAD_ID), reader=live_report_agent.live_report_reader
        )

    def test_lists_and_creates_ask_for_a_kind(self) -> None:
        with (
            patch.object(
                chat.chat_thread_service, "list_threads", AsyncMock(return_value=[])
            ) as listed,
            patch.object(
                chat.chat_thread_service,
                "create_thread",
                AsyncMock(return_value=self._live_thread()),
            ) as created,
            patch.object(chat, "live_report_project", AsyncMock()),
        ):
            _client().get("/api/chat/threads")
            _client().get("/api/chat/threads", params={"kind": "live_report"})
            response = _client().post(
                "/api/chat/threads",
                json={"kind": "live_report", "project_id": str(PROJECT_ID)},
            )
        assert [c.kwargs["kind"] for c in listed.await_args_list] == [
            ChatThreadKind.CHAT,
            ChatThreadKind.LIVE_REPORT,
        ]
        assert created.await_args is not None
        assert created.await_args.kwargs["kind"] == ChatThreadKind.LIVE_REPORT
        assert response.json()["kind"] == "live_report"

    def test_the_list_passes_its_search_and_page_on(self) -> None:
        with patch.object(
            chat.chat_thread_service, "list_threads", AsyncMock(return_value=[])
        ) as listed:
            response = _client().get(
                "/api/chat/threads",
                params={
                    "kind": "live_report",
                    "search": "cern",
                    "limit": 20,
                    "after_updated_at": "2026-11-30T10:00:00+00:00",
                    "after_id": str(THREAD_ID),
                },
            )
            too_many = _client().get("/api/chat/threads", params={"limit": 500})
            half_cursor = _client().get(
                "/api/chat/threads", params={"after_id": str(THREAD_ID)}
            )
        assert response.status_code == 200
        assert listed.await_args is not None
        kwargs = listed.await_args.kwargs
        assert (kwargs["search"], kwargs["limit"]) == ("cern", 20)
        assert kwargs["after"].id == THREAD_ID
        assert too_many.status_code == 422
        assert half_cursor.status_code == 422


DOCUMENT = ChatAttachment(
    name="report.docx", text="# Report\n\n![Fig](draftdetective://x)"
)


@pytest.mark.usefixtures("claims")
class TestLiveReportProjects:
    """A live report kept in a project: the page uploads the report there, and the
    thread reads it from the project on its first turn."""

    def _thread(self) -> ChatThread:
        thread = _thread()
        thread.kind = ChatThreadKind.LIVE_REPORT
        thread.project_id = PROJECT_ID
        return thread

    def _stream(
        self, messages: list[Any], document: Any = DOCUMENT, **body: Any
    ) -> tuple[Any, list[dict[str, Any]], AsyncMock]:
        calls: list[dict[str, Any]] = []
        read = AsyncMock(
            side_effect=document if isinstance(document, Exception) else None,
            return_value=document,
        )
        with (
            patch.object(
                chat.chat_thread_service,
                "touch_thread",
                AsyncMock(return_value=self._thread()),
            ),
            patch.object(
                chat, "load_thread_messages", AsyncMock(return_value=messages)
            ),
            patch.object(chat, "project_document", read),
            patch.object(chat, "run_chat_turn", _turn([], calls)),
        ):
            response = _client().post(
                f"/api/chat/threads/{THREAD_ID}/stream",
                json={"message": "Start", **body},
            )
        return response, calls, read

    def test_a_live_report_is_created_with_its_project(self) -> None:
        with (
            patch.object(chat, "live_report_project", AsyncMock()) as checked,
            patch.object(
                chat.chat_thread_service,
                "create_thread",
                AsyncMock(return_value=self._thread()),
            ) as created,
        ):
            response = _client().post(
                "/api/chat/threads",
                json={"kind": "live_report", "project_id": str(PROJECT_ID)},
            )
        assert response.status_code == 200
        assert response.json()["project_id"] == str(PROJECT_ID)
        checked.assert_awaited_once_with(PROJECT_ID, USER)
        assert created.await_args is not None
        assert created.await_args.kwargs["project_id"] == PROJECT_ID

    def test_only_a_live_report_takes_a_project(self) -> None:
        with patch.object(
            chat.chat_thread_service, "create_thread", AsyncMock()
        ) as created:
            response = _client().post(
                "/api/chat/threads", json={"project_id": str(PROJECT_ID)}
            )
        assert response.status_code == 422
        created.assert_not_awaited()

    def test_the_first_turn_reads_the_report_from_the_project(self) -> None:
        response, calls, read = self._stream(messages=[])
        assert response.status_code == 200
        read.assert_awaited_once_with(PROJECT_ID)
        (call,) = calls
        assert call["attachments"] == [DOCUMENT]
        # The turn's agents may view the project's images.
        assert call["build_agent"].keywords == {"project_id": PROJECT_ID}

    def test_later_turns_attach_nothing_more(self) -> None:
        response, calls, read = self._stream(messages=[HumanMessage(content="Start")])
        assert response.status_code == 200
        read.assert_not_awaited()
        (call,) = calls
        assert call["attachments"] == []
        assert call["build_agent"].keywords == {"project_id": PROJECT_ID}

    def test_an_attachment_on_the_first_turn_comes_after_the_report(self) -> None:
        extra = {"name": "notes.md", "text": "My notes."}
        response, calls, read = self._stream(messages=[], attachments=[extra])
        assert response.status_code == 200
        read.assert_awaited_once_with(PROJECT_ID)
        (call,) = calls
        assert call["attachments"] == [DOCUMENT, ChatAttachment(**extra)]

    @pytest.mark.parametrize(
        ("state", "code", "says"),
        [
            ("reading", 409, "still being read"),
            ("missing", 422, "never finished uploading"),
            ("failed", 422, "couldn't be read"),
        ],
    )
    def test_a_report_not_ready_holds_the_first_turn_and_says_why(
        self, state: str, code: int, says: str
    ) -> None:
        response, calls, _ = self._stream(messages=[], document=DocumentNotReady(state))  # type: ignore[arg-type]
        assert response.status_code == code
        assert says in response.json()["detail"]
        assert calls == []

    def test_a_live_report_without_a_project_is_refused(self) -> None:
        with patch.object(
            chat.chat_thread_service, "create_thread", AsyncMock()
        ) as created:
            response = _client().post("/api/chat/threads", json={"kind": "live_report"})
        assert response.status_code == 422
        created.assert_not_awaited()

    def test_deleting_the_live_report_releases_its_project(self) -> None:
        with (
            patch.object(
                chat.chat_thread_service,
                "get_thread",
                AsyncMock(return_value=self._thread()),
            ),
            patch.object(chat.chat_thread_service, "delete_thread", AsyncMock()) as row,
            patch.object(chat, "delete_thread_state", AsyncMock()) as state,
            patch.object(chat, "release_project", AsyncMock()) as released,
        ):
            response = _client().delete(f"/api/chat/threads/{THREAD_ID}")
        assert response.status_code == 204
        row.assert_awaited_once()
        state.assert_awaited_once_with(str(THREAD_ID))
        # The project goes too once nothing else uses it (``release_project``).
        released.assert_awaited_once_with(PROJECT_ID, USER)
