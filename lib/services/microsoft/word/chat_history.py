"""The add-in chat's conversations about a document, listed for the pane.

A pane shows any of them by naming it (``GET /word/chat/thread``); nothing is changed
on the server to switch.
"""

from sqlalchemy import select
from sqlmodel import col

from lib.config.database import get_async_db_session
from lib.models.microsoft_word_chat_thread import MicrosoftWordChatThread
from lib.services.microsoft.word import chat_threads
from lib.services.microsoft.word.handoffs import Account

# The most conversations about one document the pane lists, the latest first.
LIST_LIMIT = 50


async def for_document(account: Account, url: str) -> list[MicrosoftWordChatThread]:
    """The account's threads about this document, the latest first and at most
    ``LIST_LIMIT``."""

    async with get_async_db_session() as session:
        rows = await session.execute(
            select(MicrosoftWordChatThread)
            .where(chat_threads.owned_by(account))
            .where(chat_threads.about(url))
            .order_by(col(MicrosoftWordChatThread.last_turn_at).desc())
            .limit(LIST_LIMIT)
        )
        return list(rows.scalars().all())
