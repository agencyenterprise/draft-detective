"""Which failures the dashboard treats as the same error, and how it sizes documents."""

import uuid
from datetime import UTC, datetime, timedelta

from lib.models.workflow_run import WorkflowRunFailureReason
from lib.services.admin_dashboard.failure_grouping import (
    CHARACTERS_PER_PAGE,
    NO_MESSAGE,
    estimate_pages,
    failure_signature,
    group_causes,
)
from lib.services.admin_dashboard.failure_models import DashboardFailedRun

NOW = datetime.now(UTC)


def _run(
    message: str | None,
    workflow_type: str = "figures_tables_check",
    reason: WorkflowRunFailureReason | None = (
        WorkflowRunFailureReason.UNHANDLED_EXCEPTION
    ),
    minutes_ago: int = 0,
) -> DashboardFailedRun:
    failed_at = NOW - timedelta(minutes=minutes_ago)
    return DashboardFailedRun(
        run_id=uuid.uuid4(),
        workflow_type=workflow_type,
        workflow_name=workflow_type,
        created_at=failed_at - timedelta(minutes=1),
        started_at=None,
        failed_at=failed_at,
        reason=reason,
        message=message,
        signature=failure_signature(message),
        model=None,
        user_name=None,
        user_email=None,
        document_type=None,
        document_bytes=None,
        document_characters=None,
        estimated_pages=None,
    )


def test_the_same_error_on_different_runs_has_one_signature():
    first = failure_signature("No heartbeat for >60s; process likely crashed")
    second = failure_signature("No heartbeat for >600s; process likely crashed")

    assert first == second


def test_ids_and_hashes_are_masked():
    run_id = uuid.uuid4()
    signature = failure_signature(
        f"Run {run_id} lost lock 0x7f3a2b and file bb1217400840a31146ee606f889b422d"
    )

    assert str(run_id) not in signature
    assert "0x7f3a2b" not in signature
    assert "bb1217400840" not in signature


def test_numbers_inside_names_are_kept():
    signature = failure_signature("Use advocacy_tone_v2 instead, retry in 30s")

    assert signature == "Use advocacy_tone_v2 instead, retry in <n>s"


def test_only_the_first_line_counts():
    """A traceback or SQL statement below the error differs per run."""
    signature = failure_signature(
        '\n  (psycopg.errors.UndefinedColumn) column "x" does not exist\n'
        "[SQL: INSERT INTO issues ...]"
    )

    assert signature == '(psycopg.errors.UndefinedColumn) column "x" does not exist'


def test_a_missing_or_blank_message_is_named():
    assert failure_signature(None) == NO_MESSAGE
    assert failure_signature("  \n ") == NO_MESSAGE


def test_a_long_first_line_is_cut():
    signature = failure_signature("x" * 500)

    assert len(signature) < 250
    assert signature.endswith("…")


def test_causes_group_by_reason_and_signature_most_frequent_first():
    runs = [
        _run("Gateway returned 502", minutes_ago=1),
        _run("Pool exhausted after 30s", minutes_ago=2),
        _run(
            "Gateway returned 503", workflow_type="abbreviation_scan_v2", minutes_ago=3
        ),
        _run("Gateway returned 502", minutes_ago=4),
    ]

    causes = group_causes(runs)

    assert [(cause.signature, cause.count) for cause in causes] == [
        ("Gateway returned <n>", 3),
        ("Pool exhausted after <n>s", 1),
    ]
    assert causes[0].workflow_counts == {
        "figures_tables_check": 2,
        "abbreviation_scan_v2": 1,
    }


def test_a_cause_shows_its_most_recent_run():
    """Runs arrive newest first; the example is the one an admin can still find in the logs."""
    runs = [
        _run("Gateway returned 503", minutes_ago=1),
        _run("Gateway returned 502", minutes_ago=5),
    ]

    (cause,) = group_causes(runs)

    assert cause.example_message == "Gateway returned 503"
    assert cause.last_seen_at == runs[0].failed_at


def test_the_same_message_under_different_reasons_stays_apart():
    """A timeout and a crash can print alike; the reason is what tells them apart."""
    runs = [
        _run("Stopped", reason=WorkflowRunFailureReason.TIMEOUT),
        _run("Stopped", reason=WorkflowRunFailureReason.NO_HEARTBEAT),
    ]

    assert len(group_causes(runs)) == 2


def test_pages_are_estimated_from_the_text_length():
    assert estimate_pages(None) is None
    assert estimate_pages(0) is None
    assert estimate_pages(1) == 1
    assert estimate_pages(CHARACTERS_PER_PAGE) == 1
    assert estimate_pages(CHARACTERS_PER_PAGE * 200 + 1) == 201
