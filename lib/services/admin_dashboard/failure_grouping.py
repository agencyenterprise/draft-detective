"""Grouping failed runs by cause, and sizing their documents.

Pure functions, kept apart from the queries so the rules that decide which
failures count as "the same error" can be tested without a database.
"""

import math
import re
from collections.abc import Sequence

from pydantic import BaseModel

from lib.services.admin_dashboard.failure_models import (
    DashboardFailedRun,
    DashboardFailureCause,
)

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
# Standalone numbers only: the 2 of `advocacy_tone_v2` names a workflow.
_NUMBER = re.compile(r"(?<![A-Za-z_])\d+(?:\.\d+)*")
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


def group_causes(runs: Sequence[DashboardFailedRun]) -> list[DashboardFailureCause]:
    """Failed runs grouped by reason and signature, most frequent first.

    `runs` must be newest first: each group's example message and last-seen
    time come from the first run that lands in it.
    """
    groups: dict[tuple[str | None, str], DashboardFailureCause] = {}
    for run in runs:
        key = (run.reason.value if run.reason else None, run.signature)
        cause = groups.get(key)
        if cause is None:
            cause = DashboardFailureCause(
                reason=run.reason,
                signature=run.signature,
                example_message=run.message,
                count=0,
                last_seen_at=run.failed_at or run.created_at,
                workflow_counts={},
            )
            groups[key] = cause
        cause.count += 1
        cause.workflow_counts[run.workflow_type] = (
            cause.workflow_counts.get(run.workflow_type, 0) + 1
        )
    return sorted(
        groups.values(),
        key=lambda cause: (-cause.count, -cause.last_seen_at.timestamp()),
    )
