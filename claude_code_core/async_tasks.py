"""Small asyncio operations shared by transports and background workers."""

import asyncio
import contextlib
from collections.abc import Awaitable, Callable, Iterable
from typing import Any


async def cancel_and_wait(task: asyncio.Task[Any]) -> None:
    """Wait for cancellation cleanup. Other failures still reach the owner."""
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task


async def map_limited[T, R](
    items: Iterable[T], concurrency: int, run: Callable[[T], Awaitable[R]]
) -> list[R]:
    """Limit simultaneous calls within one batch, preserving gather's result order."""
    gate = asyncio.Semaphore(concurrency)

    async def one(item: T) -> R:
        async with gate:
            return await run(item)

    return await asyncio.gather(*(one(item) for item in items))
