import uuid
from datetime import UTC, datetime, timedelta
from enum import Enum

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    String,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlmodel import Field, SQLModel

# A running turn stamps ``turn_seen_at`` every few seconds (``turn_claims.keep``). A
# claim not stamped for this long is a turn that died without releasing it: a worker
# restart. Long turns stay claimed for as long as they run.
# The stamp runs on the same event loop as the agent, so this assumes nothing in a
# turn blocks the loop for this long (a sync parse or HTTP call in a tool). One that
# did would let a second turn claim the thread while the first still writes to it.
STALE_TURN = timedelta(minutes=2)


class ChatThreadKind(str, Enum):
    """Which agent a thread talks to, and which page shows it."""

    # The /chat page's assistant.
    CHAT = "chat"
    # The /live-reports page's orchestrator (``lib/agents/live_report_agent.py``).
    LIVE_REPORT = "live_report"


class ChatThread(SQLModel, table=True):
    """A chat thread belonging to a user: the index entry, not the conversation.

    What was said lives in the LangGraph checkpointer, keyed by this row's id
    (see ``lib/services/chat/history.py``). This table holds what the
    checkpointer cannot: who owns the thread, which agent it talks to (``kind``),
    its title, whether it is archived, and whether a turn is running on it now (see
    ``lib/services/chat/turn_claims.py``). Its id is its row's in ``conversations``
    (``lib/models/conversation.py``); deleting the thread deletes that row, and
    this one with it.
    """

    __tablename__ = "chat_threads"
    __table_args__ = (
        Index("ix_chat_threads_user_id", "user_id"),
        # A live report always keeps its document in a project. Other conversations
        # may belong to one too: a project can hold several.
        CheckConstraint(
            "kind <> 'live_report' OR project_id IS NOT NULL",
            name="ck_chat_threads_live_report_project",
        ),
    )

    id: uuid.UUID = Field(
        sa_column=Column(
            UUID(as_uuid=True),
            ForeignKey("conversations.id", ondelete="CASCADE"),
            primary_key=True,
            default=uuid.uuid4,
        ),
        description="The unique identifier for the chat thread",
    )
    user_id: uuid.UUID = Field(
        sa_column=Column(
            UUID(as_uuid=True),
            ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        description="Owner of the thread",
    )
    project_id: uuid.UUID | None = Field(
        default=None,
        sa_column=Column(
            UUID(as_uuid=True),
            # Deleting the project deletes its conversations first
            # (``projects.service.delete_project``), never from under them.
            ForeignKey("projects.id", ondelete="RESTRICT"),
            nullable=True,
            index=True,
        ),
        description=(
            "The project the conversation belongs to: a live report's holds its "
            "document, files and images. A project can hold several conversations."
        ),
    )
    kind: ChatThreadKind = Field(
        default=ChatThreadKind.CHAT,
        sa_column=Column(
            String,
            nullable=False,
            default=ChatThreadKind.CHAT.value,
            server_default=ChatThreadKind.CHAT.value,
        ),
        description="Which agent the thread talks to; fixed when the thread is created",
    )
    title: str | None = Field(
        default=None,
        sa_column=Column(String, nullable=True),
        description="Human-readable thread title (generated from the conversation)",
    )
    is_archived: bool = Field(
        default=False,
        sa_column=Column(Boolean, nullable=False, default=False),
        description="Whether the thread is archived",
    )
    created_at: datetime = Field(
        sa_column=Column(
            DateTime(timezone=True), default=datetime.utcnow, nullable=False
        ),
    )
    last_updated_at: datetime = Field(
        sa_column=Column(
            DateTime(timezone=True),
            default=datetime.utcnow,
            onupdate=datetime.utcnow,
            nullable=False,
        ),
    )
    turn_started_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True),
        description=(
            "When the turn running now began, if one is; also the claim's token "
            "(``turn_claims.claim``)"
        ),
    )
    turn_seen_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True),
        description="When the running turn last showed it was alive",
    )
    cancel_requested_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True),
        description="When someone asked the running turn to stop",
    )

    @property
    def is_running(self) -> bool:
        """Whether a turn holds the thread now: claimed, and not gone stale."""

        if self.turn_started_at is None or self.turn_seen_at is None:
            return False
        return self.turn_seen_at > datetime.now(UTC) - STALE_TURN
