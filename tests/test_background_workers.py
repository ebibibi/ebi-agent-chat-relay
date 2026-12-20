"""Periodic workers retry failed passes, but stop promptly on cancellation."""

import asyncio
from unittest.mock import AsyncMock, Mock

import pytest

from claude_code_core.async_tasks import cancel_and_wait, map_limited
from claude_discord.console import decision_defaults, night_shift, placement, push, triage
from claude_discord.ext import notice_router


@pytest.mark.parametrize(
    ("worker_type", "method", "interval"),
    [
        (decision_defaults.DecisionDefaulter, "run_once", decision_defaults.INTERVAL_SECONDS),
        (placement.PlacementBackfill, "run_once", 17),
        (triage.Triager, "run_once", 17),
        (night_shift.NightShift, "tick", night_shift.TICK_SECONDS),
        (push.PushNotifier, "tick", push.INTERVAL_SECONDS),
        (notice_router.NoticeRouter, "post_digest", notice_router.DIGEST_POLL_SECONDS),
    ],
)
async def test_pass_order_retry_and_shutdown(worker_type, method, interval, monkeypatch, caplog):
    events = []
    blocked = asyncio.Event()

    async def sleep(seconds):
        events.append(("sleep", seconds))
        assert len(events) <= 6
        if events.count("pass") == 2:
            blocked.set()
            await asyncio.Future()

    async def run(*args):
        events.append("pass")
        if events.count("pass") == 1:
            raise RuntimeError("temporary failure")

    # Exercise the real scheduling code without starting any external work.
    worker = worker_type.__new__(worker_type)
    worker._task = None
    worker.repo = Mock(init_db=AsyncMock(side_effect=lambda: events.append("init")))
    setattr(worker, method, run)
    board = AsyncMock(return_value=[])
    monkeypatch.setattr(asyncio, "sleep", sleep)
    if method != "run_once":
        worker.start()
    elif worker_type is decision_defaults.DecisionDefaulter:
        worker.start(board)
    else:
        worker.start(board, interval)

    task = worker._task
    try:
        async with asyncio.timeout(3):
            await blocked.wait()
    finally:
        await worker.stop()
    assert task.cancelled() and worker._task is None
    await worker.stop()
    prefix = ["init", ("sleep", interval)] if worker_type is placement.PlacementBackfill else []
    assert events == [*prefix, "pass", ("sleep", interval), "pass", ("sleep", interval)]
    assert board.await_count == (2 if method == "run_once" else 0)
    assert "temporary failure" in caplog.text


async def test_batch_limits_concurrency_and_keeps_input_order():
    active = peak = 0
    released = asyncio.Event()

    async def run(i):
        nonlocal active, peak
        active += 1
        peak = max(peak, active)
        if i == 0:
            await released.wait()
        else:
            await asyncio.sleep(0)
            released.set()
        active -= 1
        return i

    async with asyncio.timeout(3):
        assert await map_limited(range(5), 2, run) == list(range(5))
    assert peak == 2


async def test_shutdown_propagates_cleanup_failure():
    async def run():
        try:
            await asyncio.Future()
        finally:
            raise RuntimeError("cleanup failed")

    task = asyncio.create_task(run())
    await asyncio.sleep(0)
    with pytest.raises(RuntimeError, match="cleanup failed"):
        await cancel_and_wait(task)
