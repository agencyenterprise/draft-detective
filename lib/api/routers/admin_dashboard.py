"""Admin usage dashboard endpoints."""

import uuid
from typing import Annotated

import aiotools
from fastapi import APIRouter, Depends, Query

from lib.api.auth import require_admin
from lib.models.user import User
from lib.services.admin_dashboard.failure_models import (
    DashboardFailedRunsResponse,
    DashboardFailuresResponse,
)
from lib.services.admin_dashboard.ignored_users import get_default_ignored_users
from lib.services.admin_dashboard.models import (
    AdminDashboardResponse,
    DashboardIgnoredUser,
)
from lib.services.admin_dashboard.service import (
    CACHE_TTL_SECONDS,
    get_admin_dashboard,
    get_dashboard_failed_runs,
    get_dashboard_failures,
)

router = APIRouter(prefix="/api/admin", tags=["admin-dashboard"])

# Cache each endpoint's result (a set of sequential scans over workflow_runs) at
# the endpoint layer, the same way the duration estimates endpoint does. A few
# minutes on figures that count whole days is invisible to the reader. The
# dashboard and failures responses say when they were computed and how long
# they may be served, so the page can tell the reader what they are looking at;
# the failed-runs list is read beside them and carries neither.
#
# aiotools.lru_cache wraps async-lru, which caches the in-flight task: callers
# arriving during a miss await the same computation rather than starting their
# own. That is what keeps a refresh-happy admin — or several — down to one set
# of scans per window per interval.
#
# Each endpoint has its own cache of this size. A dashboard or failures entry
# is one (window, ignore list) pair: the UI offers four windows and most admins
# never touch the default ignore list, so the working set is a handful. A
# failed-runs entry adds the assessment and cause filters, so clicking through
# causes can fill it and evict older filters, which then cost one recompute.
# The cap keeps a caller who churns any parameter from growing a cache without
# bound.
_CACHE_MAXSIZE = 32

# A `NOT IN` over more users than this is not a dashboard filter any more. The
# multi-select is meant for a few service accounts and the odd colleague whose
# testing skews the numbers.
_MAX_EXCLUDED_USERS = 50


@aiotools.lru_cache(maxsize=_CACHE_MAXSIZE, expire_after=CACHE_TTL_SECONDS)
async def _cached_dashboard(
    days: int, ignored_user_ids: tuple[uuid.UUID, ...]
) -> AdminDashboardResponse:
    return await get_admin_dashboard(days, ignored_user_ids)


@aiotools.lru_cache(maxsize=_CACHE_MAXSIZE, expire_after=CACHE_TTL_SECONDS)
async def _cached_failures(
    days: int, ignored_user_ids: tuple[uuid.UUID, ...]
) -> DashboardFailuresResponse:
    return await get_dashboard_failures(days, ignored_user_ids)


@aiotools.lru_cache(maxsize=_CACHE_MAXSIZE, expire_after=CACHE_TTL_SECONDS)
async def _cached_failed_runs(
    days: int,
    ignored_user_ids: tuple[uuid.UUID, ...],
    workflow_type: str | None,
    cause_key: str | None,
) -> DashboardFailedRunsResponse:
    return await get_dashboard_failed_runs(
        days, ignored_user_ids, workflow_type, cause_key
    )


ExcludeUserIds = Annotated[
    list[uuid.UUID],
    Query(
        default_factory=list,
        max_length=_MAX_EXCLUDED_USERS,
        description=(
            "Users to leave out of every figure: their sign-up, their "
            "projects, the runs on those projects and the feedback on or by "
            "them. Repeat the parameter once per user. Nobody is excluded "
            "unless named here; `/api/admin/dashboard/default-ignored-users` "
            "says who the UI names by default."
        ),
    ),
]
WindowDays = Annotated[
    int,
    Query(ge=1, le=730, description="Length of the rolling window, in days."),
]


@router.get("/dashboard", response_model=AdminDashboardResponse)
async def get_dashboard(
    exclude_user_ids: ExcludeUserIds,
    days: WindowDays = 30,
    _admin: User = Depends(require_admin),
) -> AdminDashboardResponse:
    """Usage aggregates for the admin dashboard over a rolling window.

    Counts are paired with the equal-length window that preceded them so the UI
    can show a trend. Feedback is reported as counts only; text and authorship
    remain behind the per-project visibility rules of `/api/admin/feedbacks`.

    Served from a short cache (see `_cached_dashboard`); the response carries
    both the moment the figures were computed and the cache window, so the UI
    can say how stale they may be.
    """
    # Sorted and de-duplicated before it becomes a cache key: the same people
    # named in a different order, or twice, are the same figures.
    return await _cached_dashboard(days, tuple(sorted(set(exclude_user_ids))))


@router.get("/dashboard/failures", response_model=DashboardFailuresResponse)
async def get_failure_detail(
    exclude_user_ids: ExcludeUserIds,
    days: WindowDays = 30,
    _admin: User = Depends(require_admin),
) -> DashboardFailuresResponse:
    """Why runs failed over a rolling window: causes, and failure rate by document size.

    The same window and ignore list as `/api/admin/dashboard`, so these are the
    failures its per-workflow counts include. Served from the same kind of
    short cache.

    Messages are the ones each run recorded when it failed, shown to admins
    whatever the project's sharing setting: they are operational data, kept
    apart from the rule that gates opening a project. They can still carry a
    document's file name, or text a model quoted from it in a parse error.
    """
    return await _cached_failures(days, tuple(sorted(set(exclude_user_ids))))


@router.get("/dashboard/failures/runs", response_model=DashboardFailedRunsResponse)
async def get_failed_runs(
    exclude_user_ids: ExcludeUserIds,
    days: WindowDays = 30,
    workflow_type: Annotated[
        str | None,
        Query(max_length=255, description="Only runs of this workflow type slug."),
    ] = None,
    cause_key: Annotated[
        str | None,
        Query(
            max_length=1000,
            description="Only runs of this cause: a `key` from `/dashboard/failures`.",
        ),
    ] = None,
    _admin: User = Depends(require_admin),
) -> DashboardFailedRunsResponse:
    """The most recent failed runs in the window, filtered by workflow and cause.

    The same window and ignore list as `/api/admin/dashboard/failures`, whose
    causes give the `cause_key` values. Served from the same kind of short cache.
    Messages follow the same rule as there: shown whatever the project's
    sharing setting.
    """
    return await _cached_failed_runs(
        days, tuple(sorted(set(exclude_user_ids))), workflow_type, cause_key
    )


@router.get(
    "/dashboard/default-ignored-users", response_model=list[DashboardIgnoredUser]
)
async def get_dashboard_default_ignored_users(
    _admin: User = Depends(require_admin),
) -> list[DashboardIgnoredUser]:
    """The users the dashboard leaves out unless an admin changes the selection.

    Today that is the account the e2e evals run as. The dashboard endpoint
    itself excludes nobody on its own: the UI seeds its multi-select from this
    list and sends the result back as `exclude_user_ids`, so what the admin
    sees selected is exactly what the figures leave out.
    """
    return await get_default_ignored_users()
