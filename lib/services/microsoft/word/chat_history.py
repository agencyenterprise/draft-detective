"""The add-in chat's earlier conversations about a document: listed, and reopened.

``chat_threads`` keeps one current thread per account and document; New chat sets it
aside. Every thread set aside stays listed here, and reopening one makes it the current
thread again while setting the current one aside, so there is still only one.
"""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import array
from sqlmodel import col

from lib.config.database import get_async_db_session
from lib.models.microsoft_word_chat_thread import MicrosoftWordChatThread
from lib.services.microsoft.word import chat_threads
from lib.services.microsoft.word.handoffs import Account

# The most conversations about one document the pane lists, the latest first.
LIST_LIMIT = 50


def _about(url: str) -> Any:
    """Threads stored under any of the keys of the document at ``url``."""

    keys = col(MicrosoftWordChatThread.document_keys)
    return keys.op("?|")(array(chat_threads.thread_keys(url)))


async def for_document(account: Account, url: str) -> list[MicrosoftWordChatThread]:
    """The account's threads about this document, the current one and those set aside,
    the latest first and at most ``LIST_LIMIT``."""

    async with get_async_db_session() as session:
        rows = await session.execute(
            select(MicrosoftWordChatThread)
            .where(chat_threads.owned_by(account))
            .where(_about(url))
            .order_by(col(MicrosoftWordChatThread.last_turn_at).desc())
            .limit(LIST_LIMIT)
        )
        return list(rows.scalars().all())


async def reopen(account: Account, url: str, thread_id: uuid.UUID) -> bool:
    """Make one of this document's threads the current one, so the pane shows it and the
    next message goes to it. The thread current until now is set aside, as New chat does.

    False when the account has no such thread about this document.
    """

    now = datetime.now(UTC)
    async with get_async_db_session() as session:
        # As in ``current_or_new``: a first message arriving meanwhile would otherwise
        # start a thread beside the reopened one.
        await chat_threads.lock_account(session, account)
        reopened = await session.execute(
            update(MicrosoftWordChatThread)
            .where(col(MicrosoftWordChatThread.id) == thread_id)
            .where(chat_threads.owned_by(account))
            .where(_about(url))
            .values(cleared_at=None)
            .returning(col(MicrosoftWordChatThread.id))
        )
        if reopened.scalar_one_or_none() is None:
            return False
        await session.execute(
            update(MicrosoftWordChatThread)
            .where(col(MicrosoftWordChatThread.id) != thread_id)
            .where(chat_threads.owned_by(account))
            .where(_about(url))
            .where(col(MicrosoftWordChatThread.cleared_at).is_(None))
            .values(cleared_at=now)
        )
        await session.commit()
    return True
