"""Unit tests for how uvicorn's lines join the app's logging."""

import logging
from collections.abc import Iterator

import pytest

from lib.config.logger import (
    _AccessLineFilter,
    _apply_log_level,
    _route_uvicorn_through_root,
)


def _request(path: str, method: str = "GET") -> logging.LogRecord:
    """A request line as uvicorn's access logger records it."""
    return logging.LogRecord(
        "uvicorn.access",
        logging.INFO,
        __file__,
        0,
        '%s - "%s %s HTTP/%s" %d',
        ("10.40.61.20:31316", method, path, "1.1", 200),
        None,
    )


@pytest.fixture
def access_logger() -> Iterator[logging.Logger]:
    access = logging.getLogger("uvicorn.access")
    saved = (
        access.level,
        access.propagate,
        list(access.handlers),
        list(access.filters),
    )
    yield access
    access.level, access.propagate = saved[0], saved[1]
    access.handlers[:], access.filters[:] = saved[2], saved[3]


def test_health_checks_are_hidden_at_info(access_logger):
    access_logger.setLevel(logging.INFO)
    record = _request("/api/health")
    assert not _AccessLineFilter().filter(record)
    assert record.levelname == "DEBUG"


def test_health_checks_show_at_debug(access_logger):
    access_logger.setLevel(logging.DEBUG)
    record = _request("/api/health")
    assert _AccessLineFilter().filter(record)
    assert record.levelno == logging.DEBUG


def test_other_requests_stay_at_info(access_logger):
    access_logger.setLevel(logging.INFO)
    record = _request("/api/projects")
    assert _AccessLineFilter().filter(record)
    assert record.levelno == logging.INFO


def test_uvicorn_lines_reach_the_root_handlers_once(access_logger):
    access_logger.addHandler(logging.StreamHandler())  # as uvicorn's CLI sets up
    access_logger.propagate = False
    _route_uvicorn_through_root()
    _route_uvicorn_through_root()
    assert access_logger.handlers == []
    assert access_logger.propagate
    assert sum(isinstance(f, _AccessLineFilter) for f in access_logger.filters) == 1


def test_only_get_and_head_count_as_health_checks(access_logger):
    access_logger.setLevel(logging.INFO)
    assert not _AccessLineFilter().filter(_request("/api/health", "HEAD"))
    record = _request("/api/health", "POST")
    assert _AccessLineFilter().filter(record)
    assert record.levelno == logging.INFO


def test_credentials_in_the_query_are_masked(access_logger):
    record = _request("/api/project/p1/file?share_token=s3cret&page=2&code=abc")
    assert _AccessLineFilter().filter(record)
    assert record.getMessage() == (
        '10.40.61.20:31316 - "GET /api/project/p1/file'
        '?share_token=[redacted]&page=2&code=[redacted] HTTP/1.1" 200'
    )


def test_a_share_token_in_the_public_route_is_masked(access_logger):
    record = _request("/api/public/share/s3cret?x=1")
    assert _AccessLineFilter().filter(record)
    assert "s3cret" not in record.getMessage()
    assert "/api/public/share/[redacted]?x=1" in record.getMessage()


def test_a_disabled_access_log_stays_disabled(access_logger):
    access_logger.handlers.clear()  # what uvicorn's --no-access-log does
    access_logger.propagate = False
    _route_uvicorn_through_root()
    assert not access_logger.hasHandlers()
    assert not access_logger.filters


@pytest.fixture
def app_logger() -> Iterator[logging.Logger]:
    app = logging.getLogger("lib")
    saved = app.level
    yield app
    app.setLevel(saved)


def test_debug_shows_the_apps_debug_lines_and_health_checks(access_logger, app_logger):
    _apply_log_level("DEBUG")
    assert logging.getLogger("lib.workflows.runner").isEnabledFor(logging.DEBUG)
    assert _AccessLineFilter().filter(_request("/api/health"))
    assert not logging.getLogger("httpx").isEnabledFor(logging.DEBUG)


def test_unset_leaves_uvicorns_level_alone(access_logger, app_logger):
    access_logger.setLevel(logging.WARNING)  # uvicorn --log-level warning
    app_logger.setLevel(logging.NOTSET)
    _apply_log_level(None)
    assert access_logger.level == logging.WARNING
    assert app_logger.level == logging.NOTSET


def test_warning_quiets_the_app_and_the_request_log(access_logger, app_logger):
    _apply_log_level("WARNING")
    assert not logging.getLogger("lib.workflows.runner").isEnabledFor(logging.INFO)
    assert not access_logger.isEnabledFor(logging.INFO)
