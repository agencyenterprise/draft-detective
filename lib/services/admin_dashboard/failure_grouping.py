"""Grouping failed runs by cause, and sizing their documents.

Pure functions, kept apart from the queries so the rules that decide which
failures count as "the same error" can be tested without a database.
"""

import math
import re
import uuid
from collections.abc import Sequence
from datetime import datetime

from pydantic import BaseModel

from lib.models.workflow_run import WorkflowRunFailureReason
from lib.services.admin_dashboard.failure_models import DashboardFailureCause

# Measured on a 128-page RAND report: 370k characters of extracted text, about
# 2,900 a page. Tables and front matter move it around, so the dashboard calls
# the result an estimate.
CHARACTERS_PER_PAGE = 3_000

NO_MESSAGE = "No message recorded"

# Long enough to tell two errors apart, short enough to sit in a table cell.
_SIGNATURE_MAX_LENGTH = 200

_UUID = re.compile(
    r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.IGNORECASE
)
# Hashes, object addresses and other long hex runs.
_HEX = re.compile(r"\b0x[0-9a-f]+\b|\b[0-9a-f]{12,}\b", re.IGNORECASE)
# Standalone numbers only: the 2 of `advocacy_tone_v2` names a workflow. Digits
# in the lookbehind keep a match from starting partway through `v12`.
_NUMBER = re.compile(r"(?<![A-Za-z_\d])\d+(?:\.\d+)*")
_WHITESPACE = re.compile(r"\s+")


class SizeBucket(BaseModel):
    """A page range of the size breakdown: `min_pages` inclusive, `max_pages` exclusive."""

    label: str
    min_pages: int
    max_pages: int | None


# The recursion-limit failures showed up on 200–300-page documents, so the
# upper buckets are the ones worth separating.
SIZE_BUCKETS = [
    SizeBucket(label="Under 20 pages", min_pages=0, max_pages=20),
    SizeBucket(label="20–99 pages", min_pages=20, max_pages=100),
    SizeBucket(label="100–199 pages", min_pages=100, max_pages=200),
    SizeBucket(label="200 pages or more", min_pages=200, max_pages=None),
]
NO_TEXT_LABEL = "No document text"


def estimate_pages(characters: int | None) -> int | None:
    """Pages a document of this many characters is likely to have."""
    if not characters:
        return None
    return math.ceil(characters / CHARACTERS_PER_PAGE)


def failure_signature(message: str | None) -> str:
    """The message's first line with the parts that differ per run masked.

    Ids, numbers and hashes change from one run to the next while the error
    stays the same, so they become placeholders: "No heartbeat for >60s" and
    "No heartbeat for >600s" are one cause, and so are two connection errors
    naming different files.
    """
    first_line = next(
        (line.strip() for line in (message or "").splitlines() if line.strip()), ""
    )
    if not first_line:
        return NO_MESSAGE
    masked = _UUID.sub("<id>", first_line)
    masked = _HEX.sub("<id>", masked)
    masked = _NUMBER.sub("<n>", masked)
    masked = _WHITESPACE.sub(" ", masked)
    if len(masked) > _SIGNATURE_MAX_LENGTH:
        return masked[:_SIGNATURE_MAX_LENGTH] + "…"
    return masked


def cause_key(reason: WorkflowRunFailureReason | None, signature: str) -> str:
    """The one string that names a cause: what the runs endpoint filters on."""
    return f"{reason.value if reason else ''}|{signature}"


class FailureRow(BaseModel):
    """What grouping needs of a failed run: no document, so it is cheap to read."""

    run_id: uuid.UUID
    workflow_type: str
    reason: WorkflowRunFailureReason | None
    message: str | None
    created_at: datetime
    failed_at: datetime | None

    @property
    def signature(self) -> str:
        return failure_signature(self.message)

    @property
    def cause_key(self) -> str:
        return cause_key(self.reason, self.signature)

    @property
    def seen_at(self) -> datetime:
        """When it failed; a run without an end time counts from its creation."""
        return self.failed_at or self.created_at


def group_causes(rows: Sequence[FailureRow]) -> list[DashboardFailureCause]:
    """Failed runs grouped by reason and signature, most frequent first.

    A group's example message and last-seen time come from the run that failed
    last, whatever order the rows arrive in: a long run created early can fail
    after a short one created later.
    """
    groups: dict[str, DashboardFailureCause] = {}
    for row in rows:
        key = row.cause_key
        cause = groups.get(key)
        if cause is None:
            cause = DashboardFailureCause(
                key=key,
                reason=row.reason,
                signature=row.signature,
                example_message=row.message,
                count=0,
                last_seen_at=row.seen_at,
                workflow_counts={},
            )
            groups[key] = cause
        elif row.seen_at > cause.last_seen_at:
            cause.last_seen_at = row.seen_at
            cause.example_message = row.message
        cause.count += 1
        cause.workflow_counts[row.workflow_type] = (
            cause.workflow_counts.get(row.workflow_type, 0) + 1
        )
    return sorted(
        groups.values(),
        key=lambda cause: (-cause.count, -cause.last_seen_at.timestamp()),
    )
