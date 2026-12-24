"""The shared Console test helper must not hang the suite."""

from __future__ import annotations

import asyncio

from tests.console_sessions import settle


async def test_settle_lets_a_finished_task_leave_the_set() -> None:
    """A task can be done while the callback that removes it is still queued."""

    async def finished() -> None:
        return None

    task = asyncio.create_task(finished())
    await task
    tasks = {task}
    asyncio.get_running_loop().call_soon(tasks.discard, task)
    # A spinning settle() never yields, so a timeout could not stop it: count instead.
    passes = 0

    class Counted:
        @property
        def _tasks(self) -> set[asyncio.Task[None]]:
            nonlocal passes
            passes += 1
            assert passes < 100, "settle() spins without yielding to the event loop"
            return tasks

    await settle(Counted())  # type: ignore[arg-type]
    assert not tasks
