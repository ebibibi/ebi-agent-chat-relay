"""One computation for callers that overlap, without handing anyone a stale result (#2004).

The board is polled by every open tab and reads whole tables. SQLite reads in parallel
threads hand the GIL back and forth per row, so they slow each other down far more than
linearly: once polls overlapped, they arrived faster than they finished and the Console
never recovered.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Hashable
from typing import Any

#: How long a run waits for the one before it. A run that hangs must not stop the rest.
PATIENCE_SECONDS = 30.0


class SharedRuns:
    """At most one run per key at a time, and one more that everybody waiting shares.

    A caller never joins a run that is already under way: that run may have read the
    database before the change the caller just made. It joins the next one instead.
    """

    def __init__(self, *, patience: float = PATIENCE_SECONDS) -> None:
        self._patience = patience
        self._running: dict[Hashable, asyncio.Task[Any]] = {}
        self._next: dict[Hashable, asyncio.Task[Any]] = {}

    async def run[T](self, key: Hashable, compute: Callable[[], Awaitable[T]]) -> T:
        task = self._next.get(key)
        if task is None:
            task = asyncio.create_task(self._start(key, compute, self._running.get(key)))
            self._next[key] = task
        # Shielded: a caller that goes away must not cancel the run for the others.
        return await asyncio.shield(task)

    async def _start[T](
        self,
        key: Hashable,
        compute: Callable[[], Awaitable[T]],
        previous: asyncio.Task[Any] | None,
    ) -> T:
        if previous is not None:
            await asyncio.wait({previous}, timeout=self._patience)
        task = self._next.pop(key)
        self._running[key] = task
        try:
            return await compute()
        finally:
            if self._running.get(key) is task:
                del self._running[key]
