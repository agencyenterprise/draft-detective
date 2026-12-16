"""Tests for the add-in chat's routes.

They are thin, so what is pinned is the contract: every call is scoped to the signed-in
Microsoft account, a document that cannot be read is refused before anything runs, and
a turn hears about earlier suggestions. ``TestTheRequestThePaneSends`` goes through
HTTP, for what FastAPI refuses before a route runs.
"""

import uuid
from collections.abc import AsyncIterator, Iterator, MutableMapping
from datetime import UTC, datetime
from io import BytesIO
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from docx import Document
from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.testclient import TestClient
from starlette.requests import ClientDisconnect

from lib.api.addin_auth import AddinIdentity, get_addin_identity
from lib.api.routers.microsoft import word_chat, word_chat_old_panes
from lib.api.routers.microsoft.word_chat import WordChatResumeRequest
from lib.models.microsoft_word_chat_thread import MicrosoftWordChatThread
from lib.services.converters import archive_limits
from lib.services.files.image_extraction import ExtractedImage
from lib.services.microsoft.graph.documents import LoadedDocument
from lib.services.microsoft.word.handoffs import Account

ANA = Account(oid="oid-ana", tid="tid-contoso")
URL = "https://contoso.sharepoint.com/sites/Policy/Shared%20Documents/Draft.docx"
NOW = datetime.now(UTC)
OWN_KEY = "sk-ana-own"
# The real lookup; the fixture below stands it in for every other test.
API_KEY_FOR = word_chat._api_key


@pytest.fixture(autouse=True)
def no_latest_unless_patched() -> Iterator[None]:
    """The latest conversation is read from the database: a test that means it patches it."""

    unexpected = AsyncMock(
        side_effect=AssertionError("chat_threads.latest not patched")
    )
    with patch.object(word_chat.chat_threads, "latest", unexpected):
        yield


@pytest.fixture(autouse=True)
def free_conversation() -> Iterator[AsyncMock]:
    """No other turn holds the conversation, and telling the agent news is recorded."""

    with (
        patch.object(
            word_chat.chat_threads, "claim", AsyncMock(return_value=NOW)
        ) as claim,
        patch.object(word_chat.chat_threads, "release", AsyncMock()),
        patch.object(word_chat.chat_suggestions, "mark_heard", AsyncMock()),
        patch.object(word_chat, "_api_key", AsyncMock(return_value=OWN_KEY)),
    ):
        yield claim


def upload(payload: bytes) -> UploadFile:
    return UploadFile(file=BytesIO(payload), filename="Draft.docx")


def caller() -> AddinIdentity:
    return AddinIdentity(oid=ANA.oid, tid=ANA.tid, email="ana@contoso.com")


def a_thread() -> MicrosoftWordChatThread:
    return MicrosoftWordChatThread(
        id=uuid.uuid4(),
        owner_oid=ANA.oid,
        owner_tid=ANA.tid,
        document_name="Draft.docx",
        document_url=URL,
        document_keys=["path:x"],
        created_at=NOW,
        last_turn_at=NOW,
    )


async def no_events(*_args: object) -> AsyncIterator[dict]:
    return
    yield {}


class TestHistory:
    @pytest.mark.asyncio
    async def test_no_conversation_yet_is_empty(self) -> None:
        with patch.object(
            word_chat.chat_threads, "latest", AsyncMock(return_value=None)
        ) as latest:
            history = await word_chat.get_thread(url=URL, caller=caller())

        latest.assert_awaited_once_with(ANA, URL)
        assert history.thread_id is None and history.messages == []

    @pytest.mark.asyncio
    async def test_a_pane_opened_afresh_reads_the_latest_conversation(self) -> None:
        thread = a_thread()
        with (
            patch.object(
                word_chat.chat_threads, "latest", AsyncMock(return_value=thread)
            ),
            patch.object(
                word_chat, "load_thread_messages", AsyncMock(return_value=[])
            ) as load,
            patch.object(word_chat, "pending_suggestion", AsyncMock(return_value=None)),
        ):
            history = await word_chat.get_thread(url=URL, caller=caller())

        load.assert_awaited_once_with(str(thread.id), reader=word_chat.word_chat_reader)
        assert history.thread_id == thread.id

    @pytest.mark.asyncio
    async def test_a_conversation_named_is_read_for_the_caller(self) -> None:
        thread = a_thread()
        with (
            patch.object(
                word_chat.chat_threads, "find", AsyncMock(return_value=thread)
            ) as find,
            patch.object(word_chat.chat_threads, "latest") as latest,
            patch.object(word_chat, "load_thread_messages", AsyncMock(return_value=[])),
            patch.object(word_chat, "pending_suggestion", AsyncMock(return_value=None)),
        ):
            history = await word_chat.get_thread(
                url=URL, thread_id=thread.id, caller=caller()
            )

        find.assert_awaited_once_with(ANA, URL, thread.id)
        latest.assert_not_called()
        assert history.thread_id == thread.id

    @pytest.mark.asyncio
    async def test_someone_elses_or_another_documents_is_a_404(self) -> None:
        with (
            patch.object(word_chat.chat_threads, "find", AsyncMock(return_value=None)),
            pytest.raises(HTTPException) as raised,
        ):
            await word_chat.get_thread(url=URL, thread_id=uuid.uuid4(), caller=caller())

        assert raised.value.status_code == 404


class TestATurn:
    @pytest.mark.asyncio
    async def test_it_runs_for_the_caller_with_news_of_earlier_suggestions(
        self,
    ) -> None:
        thread = a_thread()
        with (
            patch.object(word_chat.chat_threads, "begin_turn", AsyncMock()) as begin,
            patch.object(
                word_chat.chat_suggestions, "for_thread", AsyncMock(return_value=[])
            ),
            patch.object(
                word_chat.chat_suggestions, "news", return_value="[news]"
            ) as news,
            patch.object(word_chat, "run_word_chat_turn") as run,
            patch.object(word_chat, "_has_document", AsyncMock(return_value=True)),
            patch.object(
                word_chat.chat_threads, "find", AsyncMock(return_value=thread)
            ) as find,
            patch.object(word_chat.chat_threads, "start") as start,
        ):
            await word_chat.stream_turn(
                url=URL,
                message="Hi",
                selection="the words",
                thread_id=thread.id,
                caller=caller(),
            )

        find.assert_awaited_once_with(ANA, URL, thread.id)
        start.assert_not_called()
        # The message titles a conversation that has no title yet.
        begin.assert_awaited_once_with(thread.id, "Hi")
        news.assert_called_once_with([])
        turn, target, api_key = run.call_args.args
        assert turn.thread_id == thread.id and turn.suggestion_news == "[news]"
        assert api_key == OWN_KEY
        assert turn.document is None and turn.selection == "the words"
        assert target.requester.oid == ANA.oid and target.chat_thread_id == thread.id

    @pytest.mark.asyncio
    async def test_a_message_naming_no_conversation_starts_one_and_names_it(
        self,
    ) -> None:
        thread = a_thread()
        user_id = uuid.uuid4()
        with (
            patch.object(
                word_chat.pane_document,
                "from_docx",
                AsyncMock(return_value=LoadedDocument(name="d", url=URL, markdown="")),
            ),
            patch.object(word_chat, "_swap_images", AsyncMock()),
            patch.object(
                word_chat.linked_users, "user_for", AsyncMock(return_value=user_id)
            ),
            patch.object(word_chat.chat_threads, "find") as find,
            patch.object(
                word_chat.chat_threads, "start", AsyncMock(return_value=thread)
            ) as start,
            patch.object(word_chat.chat_threads, "begin_turn", AsyncMock()),
            patch.object(
                word_chat.chat_suggestions, "for_thread", AsyncMock(return_value=[])
            ),
            patch.object(word_chat, "run_word_chat_turn", side_effect=no_events),
        ):
            response = await word_chat.stream_turn(
                url=URL,
                message="Hi",
                new_conversation=True,
                document=upload(b"a .docx"),
                caller=caller(),
            )

        find.assert_not_called()
        start.assert_awaited_once_with(ANA, URL, user_id)
        assert response.headers[word_chat.THREAD_ID_HEADER] == str(thread.id)

    @pytest.mark.asyncio
    async def test_a_documents_images_are_stored_for_the_conversation_first(
        self,
    ) -> None:
        thread = a_thread()
        image = ExtractedImage(
            image_path="/uploads/extracted_images/a.png",
            mime_type="image/png",
            file_size=3,
            content_hash="a",
        )
        read = LoadedDocument(
            name="Draft.docx", url=URL, markdown="# Draft", images=[image]
        )
        kept = uuid.uuid4()
        with (
            patch.object(
                word_chat.chat_threads, "find", AsyncMock(return_value=thread)
            ),
            patch.object(word_chat.chat_threads, "begin_turn", AsyncMock()),
            patch.object(
                word_chat.chat_suggestions, "for_thread", AsyncMock(return_value=[])
            ),
            patch.object(word_chat.chat_suggestions, "news", return_value=""),
            patch.object(
                word_chat.pane_document, "from_docx", AsyncMock(return_value=read)
            ),
            patch.object(
                word_chat.file_images, "add_conversation_images", AsyncMock()
            ) as store,
            patch.object(
                word_chat,
                "read_thread_file",
                AsyncMock(return_value=f"![](draftdetective://{kept}?w=1&h=1)"),
            ),
            patch.object(
                word_chat.file_images, "prune_conversation_images", AsyncMock()
            ) as prune,
            patch.object(word_chat, "run_word_chat_turn") as run,
        ):
            await word_chat.stream_turn(
                url=URL,
                message="Hi",
                thread_id=thread.id,
                document=upload(b"a .docx"),
                caller=caller(),
            )

        # The stored copy's images stay, in case this turn fails before replacing it,
        # and so do the new copy's.
        prune.assert_awaited_once_with(thread.id, keep={kept, image.id})
        store.assert_awaited_once_with(thread.id, [image])
        turn, _target, _key = run.call_args.args
        assert turn.document == read

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "named", [False, True], ids=["a new conversation", "one without it"]
    )
    async def test_a_conversation_without_the_document_asks_for_it(
        self, named: bool
    ) -> None:
        # The pane did not send the document, and the conversation has none. Nothing is
        # created for a request that cannot run: no thread, conversation or user.
        thread = a_thread()
        with (
            patch.object(
                word_chat.chat_threads, "find", AsyncMock(return_value=thread)
            ),
            patch.object(word_chat.chat_threads, "start") as start,
            patch.object(word_chat, "_has_document", AsyncMock(return_value=False)),
            patch.object(word_chat.chat_threads, "begin_turn") as begin,
            patch.object(word_chat, "run_word_chat_turn") as run,
        ):
            with pytest.raises(HTTPException) as raised:
                await word_chat.stream_turn(
                    url=URL,
                    message="And now?",
                    thread_id=thread.id if named else None,
                    new_conversation=not named,
                    caller=caller(),
                )

        assert raised.value.status_code == 409
        assert raised.value.detail == word_chat.DOCUMENT_NEEDED
        start.assert_not_called()
        begin.assert_not_called()
        run.assert_not_called()

    @pytest.mark.asyncio
    @pytest.mark.parametrize("with_document", [True, False], ids=["with", "without"])
    async def test_someone_elses_or_another_documents_conversation_is_a_404(
        self, with_document: bool
    ) -> None:
        with (
            patch.object(word_chat.chat_threads, "find", AsyncMock(return_value=None)),
            patch.object(
                word_chat.pane_document,
                "from_docx",
                AsyncMock(return_value=LoadedDocument(name="d", url=URL, markdown="")),
            ),
            patch.object(word_chat.chat_threads, "start") as start,
            patch.object(word_chat, "run_word_chat_turn") as run,
        ):
            with pytest.raises(HTTPException) as raised:
                await word_chat.stream_turn(
                    url=URL,
                    message="And this one?",
                    thread_id=uuid.uuid4(),
                    document=upload(b"a .docx") if with_document else None,
                    caller=caller(),
                )

        assert raised.value.status_code == 404
        start.assert_not_called()
        run.assert_not_called()

    @pytest.mark.asyncio
    async def test_a_file_that_is_not_a_document_is_refused_before_anything_runs(
        self,
    ) -> None:
        with patch.object(word_chat.chat_threads, "start") as start:
            with pytest.raises(HTTPException) as raised:
                await word_chat.stream_turn(
                    url=URL,
                    message="Hi",
                    document=upload(b"<x/>"),
                    caller=caller(),
                )

        assert raised.value.status_code == 422
        start.assert_not_called()

    @pytest.mark.asyncio
    async def test_a_document_too_large_is_refused_before_anything_runs(self) -> None:
        with (
            patch.object(word_chat, "MAX_DOCUMENT_BYTES", 3),
            patch.object(word_chat.pane_document, "from_docx") as convert,
            patch.object(word_chat.chat_threads, "start") as start,
        ):
            with pytest.raises(HTTPException) as raised:
                await word_chat.stream_turn(
                    url=URL,
                    message="Hi",
                    document=upload(b"<x/>"),
                    caller=caller(),
                )

        assert raised.value.status_code == 413
        convert.assert_not_called()
        start.assert_not_called()


class TestSuggestions:
    @pytest.mark.asyncio
    async def test_someone_elses_or_an_expired_one_is_a_404(self) -> None:
        suggestion_id = uuid.uuid4()
        with patch.object(
            word_chat.chat_suggestions, "suggestion_for", AsyncMock(return_value=None)
        ) as lookup:
            with pytest.raises(HTTPException) as raised:
                await word_chat.get_suggestion(suggestion_id, caller=caller())

        lookup.assert_awaited_once_with(suggestion_id, ANA)
        assert raised.value.status_code == 404


class TestResuming:
    @pytest.mark.asyncio
    async def test_nothing_paused_is_a_409(self) -> None:
        with (
            patch.object(
                word_chat.chat_threads, "find", AsyncMock(return_value=a_thread())
            ),
            patch.object(word_chat, "pending_suggestion", AsyncMock(return_value=None)),
        ):
            with pytest.raises(HTTPException) as raised:
                await word_chat.resume_turn(
                    WordChatResumeRequest(url=URL, thread_id=uuid.uuid4()),
                    caller=caller(),
                )

        assert raised.value.status_code == 409

    @pytest.mark.asyncio
    async def test_someone_elses_or_another_documents_is_a_404(self) -> None:
        with (
            patch.object(word_chat.chat_threads, "find", AsyncMock(return_value=None)),
            patch.object(word_chat, "run_word_chat_resume") as run,
        ):
            with pytest.raises(HTTPException) as raised:
                await word_chat.resume_turn(
                    WordChatResumeRequest(url=URL, thread_id=uuid.uuid4()),
                    caller=caller(),
                )

        assert raised.value.status_code == 404
        run.assert_not_called()

    @pytest.mark.asyncio
    async def test_a_card_still_waiting_is_a_409(self) -> None:
        card = MagicMock(status="pending")
        with (
            patch.object(
                word_chat.chat_threads, "find", AsyncMock(return_value=a_thread())
            ),
            patch.object(
                word_chat, "pending_suggestion", AsyncMock(return_value=uuid.uuid4())
            ),
            patch.object(
                word_chat.chat_suggestions,
                "suggestion_for",
                AsyncMock(return_value=card),
            ),
            patch.object(word_chat, "run_word_chat_resume") as run,
        ):
            with pytest.raises(HTTPException) as raised:
                await word_chat.resume_turn(
                    WordChatResumeRequest(url=URL, thread_id=uuid.uuid4()),
                    caller=caller(),
                )

        assert raised.value.status_code == 409
        run.assert_not_called()

    @pytest.mark.asyncio
    async def test_a_settled_card_carries_the_answer_on(self) -> None:
        thread = a_thread()
        card_id = uuid.uuid4()
        with (
            patch.object(
                word_chat.chat_threads, "find", AsyncMock(return_value=thread)
            ) as find,
            patch.object(
                word_chat, "pending_suggestion", AsyncMock(return_value=card_id)
            ),
            patch.object(
                word_chat.chat_suggestions,
                "suggestion_for",
                AsyncMock(return_value=MagicMock(status="applied")),
            ) as lookup,
            patch.object(word_chat.chat_threads, "begin_turn", AsyncMock()) as begin,
            patch.object(word_chat, "run_word_chat_resume") as run,
        ):
            await word_chat.resume_turn(
                WordChatResumeRequest(url=URL, thread_id=thread.id), caller=caller()
            )

        find.assert_awaited_once_with(ANA, URL, thread.id)
        lookup.assert_awaited_once_with(card_id, ANA)
        # Not a new turn: cards that settled meanwhile are still news on the next one.
        begin.assert_not_awaited()
        thread_id, target, api_key = run.call_args.args
        assert thread_id == thread.id and target.requester.oid == ANA.oid
        assert api_key == OWN_KEY


class TestTheKeyItAnswersWith:
    """The person's own OpenAI key, as on /chat; else the deployment's; else refused."""

    @staticmethod
    def keys(own: str | None, deployment: bool) -> Any:
        return (
            patch.object(
                word_chat.users, "stored_api_key", AsyncMock(return_value=own)
            ),
            patch.object(word_chat, "has_deployment_key", return_value=deployment),
        )

    @pytest.mark.asyncio
    async def test_their_own_key_comes_first(self) -> None:
        stored, deployment = self.keys("sk-own", deployment=True)
        with stored, deployment:
            assert await API_KEY_FOR(uuid.uuid4()) == "sk-own"

    @pytest.mark.asyncio
    async def test_without_one_the_deployments_key_is_used(self) -> None:
        stored, deployment = self.keys(None, deployment=True)
        with stored, deployment:
            assert await API_KEY_FOR(uuid.uuid4()) is None

    @pytest.mark.asyncio
    async def test_with_neither_it_is_refused_with_where_to_add_one(self) -> None:
        stored, deployment = self.keys(None, deployment=False)
        with stored, deployment, pytest.raises(HTTPException) as raised:
            await API_KEY_FOR(uuid.uuid4())

        assert raised.value.status_code == 403
        assert "/account" in str(raised.value.detail)

    @pytest.mark.asyncio
    async def test_the_person_is_found_on_every_message_not_off_the_conversation(
        self,
    ) -> None:
        # A conversation started before its account was linked has no user; the key
        # its person adds afterwards must still be found.
        person = uuid.uuid4()
        with (
            patch.object(
                word_chat.linked_users, "user_for", AsyncMock(return_value=person)
            ) as linked,
            patch.object(word_chat, "_api_key", AsyncMock(return_value=OWN_KEY)) as key,
            patch.object(
                word_chat.chat_threads, "find", AsyncMock(return_value=a_thread())
            ),
            patch.object(word_chat, "_has_document", AsyncMock(return_value=True)),
            patch.object(word_chat.chat_threads, "begin_turn", AsyncMock()),
            patch.object(
                word_chat.chat_suggestions, "for_thread", AsyncMock(return_value=[])
            ),
            patch.object(word_chat, "run_word_chat_turn"),
        ):
            await word_chat.stream_turn(
                url=URL, message="Hi", thread_id=uuid.uuid4(), caller=caller()
            )

        linked.assert_awaited_once()
        key.assert_awaited_once_with(person)


class TestOneTurnAtATime:
    @pytest.mark.asyncio
    async def test_a_message_while_another_turn_runs_is_refused(
        self, free_conversation: AsyncMock
    ) -> None:
        free_conversation.return_value = None
        with (
            patch.object(word_chat, "_has_document", AsyncMock(return_value=True)),
            patch.object(
                word_chat.chat_threads, "find", AsyncMock(return_value=a_thread())
            ),
            patch.object(word_chat, "run_word_chat_turn") as run,
        ):
            with pytest.raises(HTTPException) as raised:
                await word_chat.stream_turn(
                    url=URL, message="Hi", thread_id=uuid.uuid4(), caller=caller()
                )

        assert raised.value.status_code == 423
        run.assert_not_called()

    @pytest.mark.asyncio
    async def test_the_conversation_is_let_go_when_the_turn_fails_to_start(
        self,
    ) -> None:
        """A turn that fails before its stream exists never runs ``_released``."""

        thread = a_thread()
        with (
            patch.object(
                word_chat.chat_threads,
                "begin_turn",
                AsyncMock(side_effect=RuntimeError("the database went away")),
            ),
            patch.object(word_chat, "_has_document", AsyncMock(return_value=True)),
            patch.object(
                word_chat.chat_threads, "find", AsyncMock(return_value=thread)
            ),
            patch.object(word_chat.chat_threads, "release", AsyncMock()) as release,
        ):
            with pytest.raises(RuntimeError):
                await word_chat.stream_turn(
                    url=URL, message="Hi", thread_id=thread.id, caller=caller()
                )

        release.assert_awaited_once_with(thread.id, NOW)

    @pytest.mark.asyncio
    async def test_the_conversation_is_let_go_however_the_stream_ends(self) -> None:
        async def failing() -> AsyncIterator[dict]:
            yield {"t": "message", "id": "m"}
            raise RuntimeError("the model went away")

        thread_id = uuid.uuid4()
        with patch.object(word_chat.chat_threads, "release", AsyncMock()) as release:
            with pytest.raises(RuntimeError):
                async for _ in word_chat._released(failing(), thread_id, NOW):
                    pass

        # Only its own claim: a newer turn's is left alone.
        release.assert_awaited_once_with(thread_id, NOW)

    @pytest.mark.asyncio
    async def test_the_conversation_is_let_go_when_the_body_is_never_sent(
        self,
    ) -> None:
        started = False

        async def events() -> AsyncIterator[dict]:
            nonlocal started
            started = True
            yield {"t": "message", "id": "m"}

        async def gone(_message: MutableMapping[str, Any]) -> None:
            raise OSError("the client went away")

        async def receive() -> dict:
            return {"type": "http.disconnect"}

        thread_id = uuid.uuid4()
        response = word_chat._ClaimedStream(
            word_chat._released(events(), thread_id, NOW), thread_id, NOW
        )
        with patch.object(word_chat.chat_threads, "release", AsyncMock()) as release:
            with pytest.raises(ClientDisconnect):
                await response(
                    {"type": "http", "asgi": {"spec_version": "2.4"}}, receive, gone
                )

        assert not started
        release.assert_awaited_with(thread_id, NOW)

    @pytest.mark.asyncio
    async def test_news_counts_as_heard_only_once_the_turn_has_started(self) -> None:
        """A turn that fails before it stores its input has not told the agent."""

        async def never_starts() -> AsyncIterator[dict]:
            raise RuntimeError("the model was unreachable")
            yield {}

        async def starts() -> AsyncIterator[dict]:
            yield {"t": "message", "id": "m"}

        heard = AsyncMock()
        thread_id = uuid.uuid4()
        with patch.object(word_chat.chat_threads, "release", AsyncMock()):
            with pytest.raises(RuntimeError):
                async for _ in word_chat._released(
                    never_starts(), thread_id, NOW, on_start=heard
                ):
                    pass
            heard.assert_not_awaited()

            async for _ in word_chat._released(
                starts(), thread_id, NOW, on_start=heard
            ):
                pass
            heard.assert_awaited_once()


class TestTheRequestThePaneSends:
    def client(self) -> TestClient:
        app = FastAPI()
        app.include_router(word_chat.router)
        app.dependency_overrides[get_addin_identity] = caller
        return TestClient(app, raise_server_exceptions=False)

    def test_a_message_reaches_the_turn_as_a_form(self) -> None:
        # Without the document and for a new conversation, the route itself refuses it:
        # the form was read, and the turn's own rule answered.
        with patch.object(word_chat.chat_threads, "start") as start:
            response = self.client().post(
                "/chat/thread/stream",
                data={"url": URL, "message": "Hi", "new_conversation": "true"},
            )

        assert response.status_code == 409
        assert response.json()["detail"] == word_chat.DOCUMENT_NEEDED
        start.assert_not_called()

    def test_the_conversation_named_in_the_form_is_the_one_run(self) -> None:
        thread = a_thread()
        with (
            patch.object(
                word_chat.chat_threads, "find", AsyncMock(return_value=thread)
            ) as find,
            patch.object(word_chat, "_has_document", AsyncMock(return_value=True)),
            patch.object(
                word_chat.linked_users, "user_for", AsyncMock(return_value=None)
            ),
            patch.object(word_chat.chat_threads, "begin_turn", AsyncMock()),
            patch.object(
                word_chat.chat_suggestions, "for_thread", AsyncMock(return_value=[])
            ),
            patch.object(word_chat, "run_word_chat_turn", side_effect=no_events),
        ):
            response = self.client().post(
                "/chat/thread/stream",
                data={"url": URL, "message": "Hi", "thread_id": str(thread.id)},
            )

        assert response.status_code == 200
        find.assert_awaited_once_with(ANA, URL, thread.id)
        assert response.headers[word_chat.THREAD_ID_HEADER] == str(thread.id)

    def test_the_form_the_pane_sends_reaches_the_turn(self) -> None:
        # The pane builds this form by hand (frontend/lib/addin/word-chat-stream.ts),
        # not from the generated client: a field renamed here would be dropped, not
        # refused, and the document would never arrive.
        thread = a_thread()
        read = LoadedDocument(name="Draft.docx", url=URL, markdown="# Draft")

        with (
            # Linking by email reaches the database when a tenant is configured.
            patch.object(
                word_chat.linked_users, "user_for", AsyncMock(return_value=None)
            ),
            patch.object(
                word_chat.chat_threads, "start", AsyncMock(return_value=thread)
            ),
            patch.object(word_chat.chat_threads, "begin_turn", AsyncMock()),
            patch.object(
                word_chat.chat_suggestions, "for_thread", AsyncMock(return_value=[])
            ),
            patch.object(
                word_chat.pane_document, "from_docx", AsyncMock(return_value=read)
            ) as convert,
            patch.object(word_chat, "_swap_images", AsyncMock()),
            patch.object(word_chat, "run_word_chat_turn", side_effect=no_events) as run,
        ):
            response = self.client().post(
                "/chat/thread/stream",
                data={
                    "url": URL,
                    "message": "Tighten the summary",
                    "message_id": "msg-1",
                    "selection": "the summary",
                    "new_conversation": "true",
                },
                files={"document": ("document.docx", b"the .docx bytes")},
            )

        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        assert convert.await_args is not None
        assert convert.await_args.args == (b"the .docx bytes",)
        assert convert.await_args.kwargs["url"] == URL
        turn, _target, _key = run.call_args.args
        assert turn.text == "Tighten the summary" and turn.message_id == "msg-1"
        assert turn.selection == "the summary" and turn.document == read

    def test_reading_the_conversation_needs_the_document_url(self) -> None:
        with patch.object(word_chat.chat_threads, "latest") as latest:
            response = self.client().get("/chat/thread")

        assert response.status_code == 422
        latest.assert_not_called()

    def test_reading_one_takes_its_id_from_the_query(self) -> None:
        thread = a_thread()
        with (
            patch.object(
                word_chat.chat_threads, "find", AsyncMock(return_value=thread)
            ) as find,
            patch.object(word_chat, "load_thread_messages", AsyncMock(return_value=[])),
            patch.object(word_chat, "pending_suggestion", AsyncMock(return_value=None)),
        ):
            response = self.client().get(
                "/chat/thread", params={"url": URL, "thread_id": str(thread.id)}
            )

        assert response.status_code == 200
        find.assert_awaited_once_with(ANA, URL, thread.id)

    @pytest.mark.parametrize(
        "form",
        [{"url": URL, "message": ""}, {"url": URL}, {"message": "Hi"}],
        ids=["empty message", "no message", "no url"],
    )
    def test_a_turn_without_a_message_or_url_is_refused_before_anything_runs(
        self, form: dict[str, str]
    ) -> None:
        with (
            patch.object(word_chat.chat_threads, "find") as find,
            patch.object(word_chat.chat_threads, "start") as start,
        ):
            response = self.client().post("/chat/thread/stream", data=form)

        assert response.status_code == 422
        find.assert_not_called()
        start.assert_not_called()

    @pytest.mark.parametrize(
        "body",
        [{}, {"thread_id": str(uuid.uuid4())}],
        ids=["nothing", "no url"],
    )
    def test_resuming_needs_the_document_url(self, body: dict[str, str]) -> None:
        with patch.object(word_chat.chat_threads, "find") as find:
            response = self.client().post("/chat/thread/resume", json=body)

        assert response.status_code == 422
        find.assert_not_called()

    def test_a_suggestion_id_that_is_not_a_uuid_is_refused(self) -> None:
        with patch.object(word_chat.chat_suggestions, "suggestion_for") as lookup:
            response = self.client().get("/chat/suggestions/not-a-uuid")

        assert response.status_code == 422
        lookup.assert_not_called()


class TestAnOversizedDocument:
    @pytest.mark.asyncio
    async def test_is_refused_as_too_large(self) -> None:
        document = Document()
        document.add_paragraph("x " * 200_000)
        buffer = BytesIO()
        document.save(buffer)
        with (
            patch.object(archive_limits, "MAX_XML_BYTES", 1024 * 1024),
            pytest.raises(HTTPException) as raised,
        ):
            await word_chat._read_document(
                "https://example.com/doc.docx", upload(buffer.getvalue())
            )
        assert raised.value.status_code == 413


class TestPanesLoadedBeforeTheyNamedTheirConversation:
    """OLD_PANES: an open pane keeps its old code until it reloads. It names no
    conversation and means the latest one. Remove with the shim."""

    @pytest.mark.asyncio
    @pytest.mark.parametrize("latest", [True, False], ids=["one", "none yet"])
    async def test_a_message_goes_to_the_latest_conversation(
        self, latest: bool
    ) -> None:
        thread, started = a_thread(), a_thread()
        with (
            patch.object(
                word_chat.chat_threads,
                "latest",
                AsyncMock(return_value=thread if latest else None),
            ),
            patch.object(
                word_chat.pane_document,
                "from_docx",
                AsyncMock(return_value=LoadedDocument(name="d", url=URL, markdown="")),
            ),
            patch.object(word_chat, "_swap_images", AsyncMock()),
            patch.object(
                word_chat.linked_users, "user_for", AsyncMock(return_value=None)
            ),
            patch.object(
                word_chat.chat_threads, "start", AsyncMock(return_value=started)
            ),
            patch.object(word_chat.chat_threads, "begin_turn", AsyncMock()) as begin,
            patch.object(
                word_chat.chat_suggestions, "for_thread", AsyncMock(return_value=[])
            ),
            patch.object(word_chat, "run_word_chat_turn", side_effect=no_events),
        ):
            await word_chat.stream_turn(
                url=URL,
                message="And now?",
                document=upload(b"a .docx"),
                caller=caller(),
            )

        begin.assert_awaited_once_with((thread if latest else started).id, "And now?")

    @pytest.mark.asyncio
    async def test_a_resume_carries_the_latest_conversation_on(self) -> None:
        thread = a_thread()
        with (
            patch.object(
                word_chat.chat_threads, "latest", AsyncMock(return_value=thread)
            ) as latest,
            patch.object(
                word_chat, "pending_suggestion", AsyncMock(return_value=uuid.uuid4())
            ),
            patch.object(
                word_chat.chat_suggestions,
                "suggestion_for",
                AsyncMock(return_value=MagicMock(status="applied")),
            ),
            patch.object(word_chat, "run_word_chat_resume") as run,
        ):
            await word_chat.resume_turn(WordChatResumeRequest(url=URL), caller=caller())

        latest.assert_awaited_once_with(ANA, URL)
        assert run.call_args.args[0] == thread.id

    def test_new_chat_starts_an_empty_conversation_the_next_message_goes_to(
        self,
    ) -> None:
        app = FastAPI()
        app.include_router(word_chat_old_panes.router)
        app.dependency_overrides[get_addin_identity] = caller
        user_id = uuid.uuid4()
        with (
            patch.object(
                word_chat_old_panes, "linked_user", AsyncMock(return_value=user_id)
            ),
            patch.object(
                word_chat_old_panes.chat_threads,
                "start",
                AsyncMock(return_value=a_thread()),
            ) as start,
        ):
            response = TestClient(app).post("/chat/thread/clear", json={"url": URL})

        assert response.status_code == 204
        start.assert_awaited_once_with(ANA, URL, user_id)
