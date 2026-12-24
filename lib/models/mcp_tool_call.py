"""One tool call a user's MCP client made, kept to report MCP use per user.

Nothing else records it: a call that only reads leaves no trace, and a run or a
project made through MCP looks like any other. Only who called which tool and when
is kept, never the arguments or the result, which can hold document text.
"""

import uuid
from datetime import UTC, datetime

from sqlalchemy import Column, DateTime, ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID
from sqlmodel import Field, SQLModel


class MCPToolCall(SQLModel, table=True):
    __tablename__ = "mcp_tool_calls"

    id: uuid.UUID = Field(
        default_factory=uuid.uuid4,
        sa_column=Column(UUID(as_uuid=True), primary_key=True),
    )
    user_id: uuid.UUID = Field(
        sa_column=Column(
            UUID(as_uuid=True),
            ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        description="The user the client is signed in as",
    )
    tool_name: str = Field(
        sa_column=Column(String, nullable=False),
        description="The tool the client asked for",
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_column=Column(DateTime(timezone=True), nullable=False, index=True),
        description="When the call arrived, whether or not it then succeeded",
    )
