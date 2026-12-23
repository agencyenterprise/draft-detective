"""Unit tests for how uvicorn's lines join the app's logging."""

import logging
from collections.abc import Iterator

import pytest

from lib.config.logger import _HealthChecksAtDebug, _route_uvicorn_through_root


def _request(path: str) -> logging.LogRecord:
    """A request line as uvicorn's access logger records it."""
    return logging.LogRecord(
        "uvicorn.access",
        logging.INFO,
        __file__,
        0,
        '%s - "%s %s HTTP/%s" %d',
        ("10.40.61.20:31316", "GET", path, "1.1", 200),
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
    assert not _HealthChecksAtDebug().filter(record)
    assert record.levelname == "DEBUG"


def test_health_checks_show_at_debug(access_logger):
    access_logger.setLevel(logging.DEBUG)
    record = _request("/api/health")
    assert _HealthChecksAtDebug().filter(record)
    assert record.levelno == logging.DEBUG


def test_other_requests_stay_at_info(access_logger):
    access_logger.setLevel(logging.INFO)
    record = _request("/api/projects")
    assert _HealthChecksAtDebug().filter(record)
    assert record.levelno == logging.INFO


def test_uvicorn_lines_reach_the_root_handlers_once(access_logger):
    access_logger.addHandler(logging.StreamHandler())  # as uvicorn's CLI sets up
    access_logger.propagate = False
    _route_uvicorn_through_root()
    _route_uvicorn_through_root()
    assert access_logger.handlers == []
    assert access_logger.propagate
    assert sum(isinstance(f, _HealthChecksAtDebug) for f in access_logger.filters) == 1
