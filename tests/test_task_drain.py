"""Waiting for tracked tasks must let their cleanup run, or the loop never ends (#2075).

From Python 3.12 on, ``gather`` over tasks that are all finished returns without yielding.
The done callback that empties the collection is then never reached.
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any

import pytest

from claude_discord.ext.auto_complete_api import AutoCompleter
from tests.console_sessions import settle

#: A loop that never yields cannot be timed out from outside, so it is stopped from within.
MAX_ROUNDS = 1000


async def _finished_task() -> asyncio.Task[None]:
    async def work() -> None:
        return None

    task = asyncio.create_task(work())
    await task
    return task


def _limit_gather(monkeypatch: pytest.MonkeyPatch) -> None:
    rounds = 0
    real = asyncio.gather

    def counted(*tasks: Any, **kwargs: Any) -> Any:
        nonlocal rounds
        rounds += 1
        assert rounds < MAX_ROUNDS, "spinning: the cleanup callback never gets a turn"
        return real(*tasks, **kwargs)

    monkeypatch.setattr(asyncio, "gather", counted)


async def test_join_ends_when_the_cleanup_is_still_queued(monkeypatch: pytest.MonkeyPatch) -> None:
    completer = AutoCompleter.__new__(AutoCompleter)
    completer._pending = {1: await _finished_task()}
    asyncio.get_running_loop().call_soon(completer._pending.clear)
    _limit_gather(monkeypatch)
    await completer.join()
    assert completer._pending == {}


async def test_the_console_test_helper_ends_too(monkeypatch: pytest.MonkeyPatch) -> None:
    host: Any = SimpleNamespace(_tasks={await _finished_task()})
    asyncio.get_running_loop().call_soon(host._tasks.clear)
    _limit_gather(monkeypatch)
    await settle(host)
    assert host._tasks == set()
