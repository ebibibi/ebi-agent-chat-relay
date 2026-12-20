"""Scheduling shared by the relay's periodic workers."""

import asyncio
import logging
from collections.abc import Awaitable, Callable

from claude_code_core.async_tasks import cancel_and_wait


class BackgroundWorker:
    """A worker that owns one task until shutdown has finished."""

    _task: asyncio.Task[None] | None = None

    async def stop(self) -> None:
        if self._task is not None:
            await cancel_and_wait(self._task)
            self._task = None


async def repeat(
    run: Callable[[], Awaitable[object]],
    interval: Callable[[], float],
    logger: logging.Logger,
    error: str,
) -> None:
    """Run immediately, then wait after every pass, including failed passes."""
    while True:
        try:
            await run()
        except Exception:
            logger.exception(error)
        await asyncio.sleep(interval())
