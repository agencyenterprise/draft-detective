"""Unit tests for reading LOG_LEVEL."""

import pytest

from lib.config.env import _log_level


@pytest.mark.parametrize(
    ("raw", "level"),
    [
        (None, None),
        ("", None),
        ("  ", None),
        ("debug", "DEBUG"),
        (" Warning ", "WARNING"),
        ("warn", "WARNING"),
        ("fatal", "CRITICAL"),
    ],
)
def test_log_level_is_read_like_pythons_names(raw, level):
    assert _log_level(raw) == level


def test_an_unknown_log_level_is_passed_on_for_the_model_to_reject():
    assert _log_level("trace") == "TRACE"
