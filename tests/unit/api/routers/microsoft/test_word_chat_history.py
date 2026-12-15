"""Tests for the add-in chat's routes for earlier conversations.

Thin routes, so what is pinned is the contract: the list marks the current one, and
reopening is scoped to the signed-in Microsoft account and the document.
"""

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from lib.api.addin_auth import AddinIdentity, get_addin_identity
from lib.api.routers.microsoft import word_chat_history
from lib.api.routers.microsoft.word_chat_history import WordChatOpenRequest
from lib.models.microsoft_word_chat_thread import MicrosoftWordChatThread
from lib.services.microsoft.word.handoffs import Account

ANA = Account(oid="oid-ana", tid="tid-contoso")
URL = "https://contoso.sharepoint.com/sites/Policy/Shared%20Documents/Draft.docx"
NOW = datetime.now(UTC)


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


class TestEarlierConversations:
    @pytest.mark.asyncio
    async def test_the_latest_one_not_set_aside_is_the_current_one(self) -> None:
        # Two not set aside happen only when one document's URL forms met late; the
        # pane's conversation is the latest, as ``chat_threads.current`` picks it.
        aside, latest, older = a_thread(), a_thread(), a_thread()
        aside.cleared_at = NOW
        aside.title = "Check the abbreviations"
        with patch.object(
            word_chat_history.chat_history,
            "for_document",
            AsyncMock(return_value=[aside, latest, older]),
        ) as listed:
            threads = await word_chat_history.list_threads(url=URL, caller=caller())

        listed.assert_awaited_once_with(ANA, URL)
        assert [t.id for t in threads] == [aside.id, latest.id, older.id]
        assert [t.current for t in threads] == [False, True, False]
        assert threads[0].title == "Check the abbreviations"

    @pytest.mark.asyncio
    async def test_one_is_reopened_for_the_caller(self) -> None:
        thread_id = uuid.uuid4()
        with patch.object(
            word_chat_history.chat_history, "reopen", AsyncMock(return_value=True)
        ) as reopen:
            response = await word_chat_history.open_thread(
                WordChatOpenRequest(url=URL, thread_id=thread_id), caller=caller()
            )

        reopen.assert_awaited_once_with(ANA, URL, thread_id)
        assert response.status_code == 204

    @pytest.mark.asyncio
    async def test_someone_elses_or_another_documents_is_a_404(self) -> None:
        with (
            patch.object(
                word_chat_history.chat_history, "reopen", AsyncMock(return_value=False)
            ),
            pytest.raises(HTTPException) as raised,
        ):
            await word_chat_history.open_thread(
                WordChatOpenRequest(url=URL, thread_id=uuid.uuid4()), caller=caller()
            )

        assert raised.value.status_code == 404

    def test_reopening_needs_the_document_url(self) -> None:
        app = FastAPI()
        app.include_router(word_chat_history.router)
        app.dependency_overrides[get_addin_identity] = caller
        with patch.object(word_chat_history.chat_history, "reopen") as reopen:
            response = TestClient(app).post(
                "/chat/thread/open", json={"thread_id": str(uuid.uuid4())}
            )

        assert response.status_code == 422
        reopen.assert_not_called()
