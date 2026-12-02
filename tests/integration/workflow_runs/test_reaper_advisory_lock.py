"""One pod sweeps at a time, and a finished sweep gives the lock back.

Every pod runs the reaper loop; the Postgres advisory lock is what keeps two of
them from failing the same stuck runs at once. The unit tests patch the lock
out, so this is where the real one is exercised.

The release is checked in `pg_locks`, not by locking again: an advisory lock
belongs to a connection, and the pool may hand the next sweep the very
connection that still holds it, where `pg_try_advisory_lock` succeeds again.
"""

import pytest
from sqlalchemy import text

from lib.config.database import get_async_db_session
from lib.services.workflow_runs.reaper import (
    REAPER_ADVISORY_LOCK_KEY,
    _reaper_advisory_lock,
)


async def _holders() -> int:
    """Connections holding the reaper lock in this database. A bigint key is
    split into classid (high 32 bits) and objid (low 32 bits), with objsubid 1.
    `pg_locks` spans the cluster, and the dev servers' reapers take the same key
    in the dev database, so the database filter keeps them out of the count."""
    async with get_async_db_session() as session:
        result = await session.execute(
            text(
                "SELECT count(*) FROM pg_locks"
                " WHERE locktype = 'advisory' AND granted AND objsubid = 1"
                " AND database = (SELECT oid FROM pg_database"
                " WHERE datname = current_database())"
                " AND ((classid::bigint << 32) | objid::bigint) = :key"
            ),
            {"key": REAPER_ADVISORY_LOCK_KEY},
        )
        return int(result.scalar_one())


@pytest.mark.asyncio
async def test_one_sweep_at_a_time_and_the_lock_comes_back() -> None:
    """One test, not three: xdist workers run tests in parallel, and separate
    tests would see each other's hold on this one cluster-wide lock."""
    async with _reaper_advisory_lock() as first:
        assert first is True
        assert await _holders() == 1

        async with _reaper_advisory_lock() as second:
            assert second is False

        # The refused sweep released nothing it didn't hold.
        assert await _holders() == 1

    assert await _holders() == 0

    with pytest.raises(RuntimeError):
        async with _reaper_advisory_lock() as acquired:
            assert acquired is True
            raise RuntimeError("sweep failed")

    assert await _holders() == 0
