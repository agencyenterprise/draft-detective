"""The add-in chat's threads: any number per account and document.

Scoped like handoffs, to the Microsoft account the pane is signed in as (its Entra
object id, and its tenant when known), never to an email address. A thread is found by
the document's URL the way handoffs are: Word reports different URL forms in different
clients, so a thread stores every key its URL yields and matches on any of them.

The pane names the thread it shows, and its messages go there; a message naming none
starts one. Nothing on the server says which thread is current, so two panes on one
document can each show their own. A pane opened afresh shows the ``latest``: the one
with the most recent message.
"""

import uuid
from datetime import UTC, datetime, timedelta
from pathlib import PurePosixPath
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

from sqlalchemy import and_, or_, select, update
from sqlalchemy.dialects.postgresql import array
from sqlmodel import col

from lib.config.database import get_async_db_session
from lib.models.conversation import ConversationKind
from lib.models.microsoft_word_chat_thread import MicrosoftWordChatThread
from lib.services import conversations
from lib.services.microsoft.word.handoffs import Account, keys_for_url

# A document never saved has no URL. The pane sends a key of its own instead,
# ``unsaved:<id>`` (``chatDocumentKey`` in ``frontend/lib/addin/pane-document.ts``), so
# each unsaved document gets its own conversation. ``UNSAVED`` is only for a pane that
# sends nothing at all.
UNSAVED = "unsaved"
PANE_KEY_PREFIX = "unsaved:"


def thread_keys(url: str) -> list[str]:
    """The keys a thread for the document at ``url`` is stored and found under."""

    if keys := keys_for_url(url):
        return sorted(keys)
    url = url.strip()
    return [f"url:{url.lower()}"] if url else [UNSAVED]


def document_name(url: str) -> str:
    """A name for the document, from its URL. Word gives the pane nothing better.

    A ``…/_layouts/15/Doc.aspx?sourcedoc=…&file=Draft.docx`` link names the page in its
    path and the document in ``file``, so that wins when present.
    """

    if url.startswith(PANE_KEY_PREFIX):
        return "this document"
    parsed = urlparse(url)
    if named := parse_qs(parsed.query).get("file"):
        return named[0]
    name = PurePosixPath(unquote(parsed.path)).name
    return name or "this document"


# The longest title kept, in characters: a line of the pane's list, with room to spare.
MAX_TITLE_LENGTH = 80


def title_from(message: str) -> str:
    """A conversation's title, from its first message: one line, at most
    ``MAX_TITLE_LENGTH`` characters."""

    line = " ".join(message.split())
    if len(line) <= MAX_TITLE_LENGTH:
        return line
    return line[: MAX_TITLE_LENGTH - 1].rstrip() + "…"


def owned_by(account: Account) -> Any:
    """Threads the account owns: its object id, and its tenant when both name one."""

    mine = col(MicrosoftWordChatThread.owner_oid) == account.oid
    if not account.tid:
        return mine
    return and_(
        mine,
        or_(
            col(MicrosoftWordChatThread.owner_tid).is_(None),
            col(MicrosoftWordChatThread.owner_tid) == account.tid,
        ),
    )


def about(url: str) -> Any:
    """Threads stored under any of the keys of the document at ``url``."""

    keys = col(MicrosoftWordChatThread.document_keys)
    return keys.op("?|")(array(thread_keys(url)))


async def find(
    account: Account, url: str, thread_id: uuid.UUID
) -> MicrosoftWordChatThread | None:
    """The account's thread with this id about this document; None for someone else's,
    another document's or none at all."""

    async with get_async_db_session() as session:
        rows = await session.execute(
            select(MicrosoftWordChatThread)
            .where(col(MicrosoftWordChatThread.id) == thread_id)
            .where(owned_by(account))
            .where(about(url))
        )
        return rows.scalars().first()


async def latest(account: Account, url: str) -> MicrosoftWordChatThread | None:
    """The account's thread about this document with the most recent message: the one
    a pane opened afresh shows. A thread an old pane's New chat set aside isn't, until
    it has a message again (OLD_PANES, ``cleared_at``)."""

    async with get_async_db_session() as session:
        rows = await session.execute(
            select(MicrosoftWordChatThread)
            .where(owned_by(account))
            .where(about(url))
            .where(col(MicrosoftWordChatThread.cleared_at).is_(None))
            .order_by(col(MicrosoftWordChatThread.last_turn_at).desc())
            .limit(1)
        )
        return rows.scalars().first()


async def start(
    account: Account, url: str, user_id: uuid.UUID | None
) -> MicrosoftWordChatThread:
    """A new thread about this document, listed under ``user_id`` when there is one."""

    now = datetime.now(UTC)
    async with get_async_db_session() as session:
        thread = MicrosoftWordChatThread(
            id=await conversations.start(session, ConversationKind.WORD, user_id),
            owner_oid=account.oid,
            owner_tid=account.tid,
            document_name=document_name(url),
            document_url=url,
            document_keys=thread_keys(url),
            created_at=now,
            last_turn_at=now,
        )
        session.add(thread)
        await session.commit()
        await session.refresh(thread)
    return thread


# A claim older than this is a turn that died without releasing it (a worker restart).
# Longer than any real turn: a long check runs for minutes.
STALE_CLAIM = timedelta(minutes=30)


async def claim(thread_id: uuid.UUID) -> datetime | None:
    """Take the thread for one turn: the claim's token, or None while another holds it.

    Two panes on one document, or a message and a resume, would otherwise run the agent
    on the same LangGraph thread at once, one checkpoint overwriting the other. The
    token is what ``release`` checks, so a turn can only let go of its own claim.
    """

    now = datetime.now(UTC)
    async with get_async_db_session() as session:
        claimed = await session.execute(
            update(MicrosoftWordChatThread)
            .where(col(MicrosoftWordChatThread.id) == thread_id)
            .where(
                or_(
                    col(MicrosoftWordChatThread.running_since).is_(None),
                    col(MicrosoftWordChatThread.running_since) < now - STALE_CLAIM,
                )
            )
            .values(running_since=now)
            .returning(col(MicrosoftWordChatThread.running_since))
        )
        token = claimed.scalar_one_or_none()
        await session.commit()
    return token


async def release(thread_id: uuid.UUID, token: datetime) -> None:
    """Let the next turn run, if this turn still holds the claim.

    A turn that stalled past ``STALE_CLAIM`` may have had its claim taken by another:
    releasing that one would let a third run alongside it.
    """

    async with get_async_db_session() as session:
        await session.execute(
            update(MicrosoftWordChatThread)
            .where(col(MicrosoftWordChatThread.id) == thread_id)
            .where(col(MicrosoftWordChatThread.running_since) == token)
            .values(running_since=None)
        )
        await session.commit()


async def begin_turn(thread_id: uuid.UUID, message: str) -> None:
    """Stamp a new turn, and title the thread after ``message`` if it has no title yet.

    The stamp puts the thread first among the account's threads for the document
    (``latest``, ``chat_history.for_document``). What counts as news to the agent is not decided by
    time: each settled suggestion is told once, by ``heard_at``
    (``chat_suggestions.unheard``).
    """

    async with get_async_db_session() as session:
        thread = await session.get(MicrosoftWordChatThread, thread_id)
        if thread is None:
            return
        thread.last_turn_at = datetime.now(UTC)
        thread.cleared_at = None  # OLD_PANES: a set-aside thread reopened and used
        if not thread.title:
            thread.title = title_from(message) or None
        session.add(thread)
        await session.commit()
