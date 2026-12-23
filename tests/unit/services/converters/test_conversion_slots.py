"""Unit tests for the PDF conversion slots shared by the API's worker processes."""

import threading
from collections.abc import Iterator
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

import pytest

from lib.services.converters.conversion_slots import conversion_slot

MODULE = "lib.services.converters.conversion_slots"


class Conversion(threading.Thread):
    """A conversion that takes a slot, signals it, and holds it until released."""

    def __init__(self) -> None:
        super().__init__(daemon=True)
        self.started = threading.Event()
        self.release = threading.Event()

    def run(self) -> None:
        with conversion_slot():
            self.started.set()
            self.release.wait(5)


@pytest.fixture
def slots(tmp_path: Path) -> Iterator[None]:
    with (
        patch(f"{MODULE}._LOCK_DIR", tmp_path),
        patch(f"{MODULE}._POLL_SECONDS", 0.01),
    ):
        yield


@pytest.mark.parametrize("count", [1, 2, 3])
def test_runs_as_many_conversions_at_once_as_there_are_slots(slots, count):
    with patch(f"{MODULE}.config.PARALLEL_PDF_CONVERSIONS", count), ExitStack() as held:
        for _ in range(count):
            held.enter_context(conversion_slot())
        waiting = Conversion()
        waiting.start()
        assert not waiting.started.wait(0.3)
        held.close()
        assert waiting.started.wait(2)
        waiting.release.set()
        waiting.join(2)


def test_a_waiting_conversion_gets_the_slot_before_a_later_one(slots):
    with patch(f"{MODULE}.config.PARALLEL_PDF_CONVERSIONS", 1):
        first, waiting, later = Conversion(), Conversion(), Conversion()
        first.start()
        assert first.started.wait(2)
        waiting.start()
        assert not waiting.started.wait(0.2)  # queued on the turnstile, polling
        later.start()
        first.release.set()
        assert waiting.started.wait(2)
        assert not later.started.is_set()
        for conversion in (waiting, later):
            conversion.release.set()
        for conversion in (first, waiting, later):
            conversion.join(2)
        assert later.started.is_set()
