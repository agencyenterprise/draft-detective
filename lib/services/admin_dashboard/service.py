"""Assembles the admin usage dashboard payload."""

import asyncio
import uuid
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from lib.config.database import get_async_db_session
from lib.services.admin_dashboard import (
    chat_queries,
    failure_queries,
    queries,
    size_queries,
    user_queries,
)
from lib.services.admin_dashboard.failure_grouping import (
    CHARACTERS_PER_PAGE,
    group_causes,
)
from lib.services.admin_dashboard.failure_models import (
    DashboardFailedRunsResponse,
    DashboardFailuresResponse,
)
from lib.services.admin_dashboard.models import AdminDashboardResponse
from lib.services.admin_dashboard.window import DashboardWindow

# Assessments rank first, so a short list would cut off exactly the people who
# only use the Word add-in or MCP. This only bounds the payload.
_TOP_USERS_LIMIT = 100

# The failed-runs table is for reading, newest first: past this many, the
# causes above it summarise the rest.
_FAILED_RUNS_LISTED = 200

# One dashboard computation at a time per worker process.
#
# Every aggregate here is a sequential scan of `workflow_runs`, and one request
# holds its connection for the whole set (~200 ms against 100k runs). The engine
# pool is 8 connections plus 3 overflow, shared with every other request the
# worker serves, so unbounded concurrency on this endpoint is what would make
# the rest of the app crawl: measured at 25 concurrent requests, an ordinary
# /api/projects call went from 24 ms to 780 ms. The endpoint layer's TTL cache
# already collapses repeat loads of the same window; this bounds the remaining
# case — several distinct windows requested at once — to a single connection.
# Requests queue instead of competing, which is the right trade for a page a
# handful of admins open.
_COMPUTATION_SLOT = asyncio.Semaphore(1)

# How long the endpoint may serve a computed payload before recomputing. Lives
# here rather than in the router so the router's cache decorator and the
# `cache_ttl_seconds` the response advertises to the UI cannot drift apart: the
# page tells the reader this number, and it has to be the real one.
CACHE_TTL_SECONDS = 300

# A pathological plan (a much larger table, a bad statistics day) must not pin
# the connection indefinitely, since callers are queued behind it. Nothing here
# comes close: the widest window measures ~225 ms.
_STATEMENT_TIMEOUT_MS = 15_000


@asynccontextmanager
async def _snapshot_session() -> AsyncIterator[AsyncSession]:
    """A session whose queries all see one snapshot, under a statement timeout."""
    async with get_async_db_session() as session:
        # One snapshot for every aggregate. Without it they run under READ
        # COMMITTED and each sees its own moment, so a run written mid-request
        # can be counted by the activity series but not by the headline above
        # it — the same quantity, disagreeing with itself on one screen.
        # Read-only REPEATABLE READ cannot raise a serialization failure, so
        # this costs nothing but the snapshot. Must precede any query in the
        # transaction.
        await session.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ"))

        # SET LOCAL scopes the timeout to this transaction, so it is undone
        # when the session's connection returns to the shared pool.
        await session.execute(
            text(f"SET LOCAL statement_timeout = {_STATEMENT_TIMEOUT_MS}")
        )
        yield session


async def get_admin_dashboard(
    days: int, ignored_user_ids: Sequence[uuid.UUID] = ()
) -> AdminDashboardResponse:
    """Every dashboard aggregate for a rolling window of `days`.

    `ignored_user_ids` are left out of every figure — see the queries module
    for what that removes. The response echoes them sorted and de-duplicated,
    so the same selection always describes itself the same way.

    The aggregates are independent, but they share one session and run
    sequentially: they are all scans of the same few tables, and the async
    engine's pool is small enough that fanning one request across several
    connections is the wrong trade.

    Callers reaching the endpoint go through its TTL cache; this function
    always recomputes.
    """
    ignored = sorted(set(ignored_user_ids))

    async with _COMPUTATION_SLOT:
        # Inside the slot, not before it: `period_end` is what the page prints
        # as "as of", so it has to be the moment the figures were computed. A
        # request that waited its turn behind several others would otherwise
        # advertise the moment it joined the queue.
        window = DashboardWindow.for_days(days)

        async with _snapshot_session() as session:
            total_users, new_users = await queries.get_user_metrics(
                session, window, ignored
            )
            projects_created = await queries.get_project_metrics(
                session, window, ignored
            )
            assessments_run = await queries.get_assessment_metrics(
                session, window, ignored
            )
            active_users = await queries.get_active_user_metrics(
                session, window, ignored
            )
            feedback_received, feedback = await queries.get_feedback_metrics(
                session, window, ignored
            )
            activity = await queries.get_activity(session, window, ignored)
            workflows = await queries.get_workflow_usage(session, window, ignored)
            top_users = await user_queries.get_top_users(
                session, window, _TOP_USERS_LIMIT, ignored
            )
            chat_surfaces = await chat_queries.get_chat_surfaces(
                session, window, ignored
            )
            chat_activity = await chat_queries.get_chat_activity(
                session, window, ignored
            )

    return AdminDashboardResponse(
        period_days=window.days,
        period_start=window.start,
        period_end=window.end,
        granularity=window.granularity,
        cache_ttl_seconds=CACHE_TTL_SECONDS,
        ignored_user_ids=ignored,
        total_users=total_users,
        active_users=active_users,
        new_users=new_users,
        projects_created=projects_created,
        assessments_run=assessments_run,
        feedback_received=feedback_received,
        activity=activity,
        workflows=workflows,
        top_users=top_users,
        feedback=feedback,
        chat_surfaces=chat_surfaces,
        chat_activity=chat_activity,
    )


async def get_dashboard_failures(
    days: int, ignored_user_ids: Sequence[uuid.UUID] = ()
) -> DashboardFailuresResponse:
    """Why runs failed in a rolling window of `days`.

    Same window, ignore list and computation slot as `get_admin_dashboard`,
    so its failures are the ones the dashboard's "Failed" figures count.
    """
    ignored = sorted(set(ignored_user_ids))

    async with _COMPUTATION_SLOT:
        window = DashboardWindow.for_days(days)
        async with _snapshot_session() as session:
            total_failed = await failure_queries.count_failed_runs(
                session, window, ignored
            )
            rows = await failure_queries.get_failure_rows(session, window, ignored)
            size_buckets = await size_queries.get_size_buckets(session, window, ignored)

    return DashboardFailuresResponse(
        period_days=window.days,
        period_start=window.start,
        period_end=window.end,
        cache_ttl_seconds=CACHE_TTL_SECONDS,
        characters_per_page=CHARACTERS_PER_PAGE,
        total_failed=total_failed,
        causes=group_causes(rows),
        causes_cover=len(rows),
        size_buckets=size_buckets.overall,
        size_buckets_by_workflow=size_buckets.by_workflow,
    )


async def get_dashboard_failed_runs(
    days: int,
    ignored_user_ids: Sequence[uuid.UUID] = (),
    workflow_type: str | None = None,
    cause_key: str | None = None,
) -> DashboardFailedRunsResponse:
    """The most recent failed runs of one workflow, one cause, both or neither.

    Filtered here rather than in the page so a cause or workflow whose failures
    are all older than the newest few still lists its own runs.
    """
    ignored = sorted(set(ignored_user_ids))

    async with _COMPUTATION_SLOT:
        window = DashboardWindow.for_days(days)
        async with _snapshot_session() as session:
            rows = await failure_queries.get_failure_rows(
                session, window, ignored, workflow_type
            )
            matching = [
                row for row in rows if cause_key is None or row.cause_key == cause_key
            ]
            runs = await failure_queries.get_failed_run_details(
                session, [row.run_id for row in matching[:_FAILED_RUNS_LISTED]]
            )

    return DashboardFailedRunsResponse(matching=len(matching), runs=runs)
