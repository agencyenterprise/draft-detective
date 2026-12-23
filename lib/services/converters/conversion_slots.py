"""How many PDFs convert at once across the API's worker processes.

The workers share one container's CPU and memory, so the limit holds across
them: each slot is a lock file, and a conversion holds one while it runs. A
conversion uses about 2 CPU cores and 0.5 to 0.9 GB, so on 4 cores a second one
adds 60% throughput and a third almost nothing (PARALLEL_PDF_CONVERSIONS).

Waiters take turns: each first queues on one more lock file, the turnstile, and
only its holder looks for a free slot. A worker that frees a slot and wants
another queues behind the others instead of taking it straight back.
"""

import asyncio
import fcntl
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import IO

from lib.config.env import config

# Queues the PDFs of one worker process without holding threads.
PROCESS_SLOTS = asyncio.Semaphore(config.PARALLEL_PDF_CONVERSIONS)
_LOCK_DIR = Path(tempfile.gettempdir())
_POLL_SECONDS = 0.25


def _lock_file(name: str) -> IO[str]:
    return (_LOCK_DIR / f"draft-detective-opendataloader-{name}.lock").open("w")


def _take_free_slot() -> IO[str] | None:
    for index in range(config.PARALLEL_PDF_CONVERSIONS):
        lock = _lock_file(str(index))
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            lock.close()
            continue
        return lock
    return None


@contextmanager
def conversion_slot() -> Iterator[None]:
    """Hold one of the container's conversion slots, waiting a turn for one."""
    with _lock_file("turnstile") as turnstile:
        fcntl.flock(turnstile, fcntl.LOCK_EX)
        while (slot := _take_free_slot()) is None:
            time.sleep(_POLL_SECONDS)
    try:
        yield
    finally:
        slot.close()  # closing the file releases its lock
