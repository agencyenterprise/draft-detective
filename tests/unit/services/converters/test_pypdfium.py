"""PDFium is used by one thread at a time, even when a caller is cancelled."""

import asyncio
import threading

import pytest

from lib.services.converters.pypdfium import run_holding_pdfium


@pytest.mark.asyncio
async def test_a_cancelled_call_keeps_others_out_until_its_thread_ends():
    started, finish = threading.Event(), threading.Event()

    def slow() -> None:
        started.set()
        finish.wait(5)

    first = asyncio.create_task(run_holding_pdfium(slow))
    await asyncio.to_thread(started.wait, 5)
    first.cancel()
    with pytest.raises(asyncio.CancelledError):
        await first

    second = asyncio.create_task(run_holding_pdfium(finish.is_set))
    await asyncio.sleep(0.05)
    assert not second.done()

    finish.set()
    assert await asyncio.wait_for(second, 5) is True


@pytest.mark.asyncio
async def test_a_failing_call_lets_the_next_one_in():
    def fail() -> None:
        raise ValueError("broken")

    with pytest.raises(ValueError, match="broken"):
        await run_holding_pdfium(fail)

    assert await asyncio.wait_for(run_holding_pdfium(lambda: 1), 5) == 1
