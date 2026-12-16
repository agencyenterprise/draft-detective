"""Tests for the add-in chat's route listing earlier conversations.

A thin route, so what is pinned is the contract: the list is the signed-in Microsoft
account's, about the document, the latest first.
"""

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from lib.api.addin_auth import AddinIdentity, get_addin_identity
from lib.api.routers.microsoft import word_chat_history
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
    async def test_they_are_listed_for_the_caller_in_the_order_given(self) -> None:
        latest, older = a_thread(), a_thread()
        latest.title = "Check the abbreviations"
        with patch.object(
            word_chat_history.chat_history,
            "for_document",
            AsyncMock(return_value=[latest, older]),
        ) as listed:
            threads = await word_chat_history.list_threads(url=URL, caller=caller())

        listed.assert_awaited_once_with(ANA, URL)
        assert [t.id for t in threads] == [latest.id, older.id]
        assert threads[0].title == "Check the abbreviations"

    def test_listing_needs_the_document_url(self) -> None:
        app = FastAPI()
        app.include_router(word_chat_history.router)
        app.dependency_overrides[get_addin_identity] = caller
        with patch.object(word_chat_history.chat_history, "for_document") as listed:
            response = TestClient(app).get("/chat/threads")

        assert response.status_code == 422
        listed.assert_not_called()
