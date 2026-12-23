"""Writes LangGraph checkpoints by hand, for tests of what is counted from them."""

import json
import uuid
from datetime import datetime

import psycopg
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg.rows import dict_row
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from lib.agents.checkpointer import SETUP_LOCK_KEY
from lib.config.env import config


async def create_checkpoint_tables() -> None:
    """LangGraph's tables, which the app creates on first use, not by migration."""
    async with await psycopg.AsyncConnection.connect(
        config.DATABASE_URL, autocommit=True, row_factory=dict_row
    ) as conn:
        await conn.execute("SELECT pg_advisory_lock(%s)", (SETUP_LOCK_KEY,))
        try:
            await AsyncPostgresSaver(conn=conn).setup()
        finally:
            await conn.execute("SELECT pg_advisory_unlock(%s)", (SETUP_LOCK_KEY,))


async def add_checkpoint(
    session: AsyncSession,
    thread_id: str,
    at: datetime,
    *,
    source: str = "input",
    sender: str = "someone",
    namespace: str = "",
) -> None:
    metadata = {"source": source, "step": -1, "langfuse_user_id": sender}
    await session.execute(
        text(
            "INSERT INTO checkpoints (thread_id, checkpoint_ns, checkpoint_id, "
            "checkpoint, metadata) VALUES (:thread, :ns, :id, "
            "CAST(:checkpoint AS jsonb), CAST(:metadata AS jsonb))"
        ),
        {
            "thread": thread_id,
            "ns": namespace,
            "id": str(uuid.uuid4()),
            "checkpoint": json.dumps({"ts": at.isoformat()}),
            "metadata": json.dumps(metadata),
        },
    )
