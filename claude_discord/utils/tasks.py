"""Helpers for background tasks tracked by their owners."""

import asyncio
from typing import Any


async def drain_tasks(tasks: set[asyncio.Task[Any]]) -> None:
    """Wait until done callbacks remove every task, including newly spawned work."""
    while tasks:
        await asyncio.gather(*tasks, return_exceptions=True)
        # gather can finish synchronously for an already-complete batch.
        # Give queued done callbacks a turn before inspecting the live set again.
        await asyncio.sleep(0)
