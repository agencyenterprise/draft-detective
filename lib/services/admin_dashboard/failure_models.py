"""Response models for the dashboard's failure detail.

The main dashboard payload counts failed runs per workflow. These models say
why they failed: the causes grouped by message, the failed runs themselves,
and how the failure rate moves with the size of the document.
"""

import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from lib.models.workflow_run import WorkflowRunFailureReason


class DashboardFailureCause(BaseModel):
    """Failed runs that share a reason and the first line of their message."""

    key: str = Field(
        description=(
            "Identifies the cause: pass it as `cause_key` to "
            "`/api/admin/dashboard/failures/runs` for its runs"
        )
    )
    reason: WorkflowRunFailureReason | None = Field(
        description="Why the run was failed. NULL on runs failed before reasons were recorded"
    )
    signature: str = Field(
        description=(
            "The message's first line with ids, numbers and paths masked, so "
            "the same error on different runs groups together"
        )
    )
    example_message: str | None = Field(
        description="The full message of the run in the group that failed last"
    )
    count: int
    last_seen_at: datetime = Field(
        description="When the group's latest run failed (or was created, if it has no end time)"
    )
    workflow_counts: dict[str, int] = Field(
        description="Failed runs in this group per workflow type slug"
    )


class DashboardFailedRun(BaseModel):
    """One failed run, with what is known about its document."""

    run_id: uuid.UUID
    workflow_type: str
    workflow_name: str
    created_at: datetime
    started_at: datetime | None = Field(
        description="NULL when the run failed before it ever started"
    )
    failed_at: datetime | None
    reason: WorkflowRunFailureReason | None
    message: str | None
    signature: str
    cause_key: str = Field(description="The `key` of the cause the run belongs to")
    model: str | None = Field(
        description="The model chosen for the run; NULL means the default model"
    )
    user_name: str | None
    user_email: str | None
    document_type: str | None = Field(description="MIME type of the main document")
    document_bytes: int | None
    document_characters: int | None = Field(
        description="Length of the main document's text, NULL when it has none"
    )
    estimated_pages: int | None


class DashboardSizeBucket(BaseModel):
    """Runs on documents of one size range, and how many of them failed."""

    label: str
    min_pages: int | None = Field(description="Inclusive; NULL for runs without text")
    max_pages: int | None = Field(description="Exclusive; NULL when unbounded")
    runs: int
    failed: int


class DashboardFailuresResponse(BaseModel):
    """Why runs failed in the window."""

    period_days: int
    period_start: datetime
    period_end: datetime
    cache_ttl_seconds: int
    characters_per_page: int = Field(
        description="The page estimate divides a document's text length by this"
    )
    total_failed: int
    causes: list[DashboardFailureCause] = Field(description="Most frequent first")
    causes_cover: int = Field(
        description=(
            "How many failed runs the causes were grouped from: the most recent "
            "ones, up to a cap. Less than `total_failed` only in a window with "
            "more failures than the cap"
        )
    )
    size_buckets: list[DashboardSizeBucket] = Field(
        description="Every run in the window by document size, smallest first"
    )
    size_buckets_by_workflow: dict[str, list[DashboardSizeBucket]] = Field(
        description=(
            "The same breakdown per workflow type slug, for the workflow types "
            "that ran in the window"
        )
    )


class DashboardFailedRunsResponse(BaseModel):
    """The failed runs matching a filter, newest first."""

    matching: int = Field(
        description=(
            "Failed runs that match, among the ones the causes were grouped "
            "from (see `causes_cover`)"
        )
    )
    runs: list[DashboardFailedRun] = Field(
        description="The most recent of them, capped"
    )
