"""Overlapping board requests share one computation (#2004)."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiohttp.test_utils import TestClient, TestServer

from claude_code_core import sqlite_pool
from claude_discord.console.auth import ConsoleAuthConfig, ConsoleAuthenticator
from claude_discord.console.server import ConsoleServer
from claude_discord.console.shared_runs import SharedRuns
from claude_discord.console.work_repo import WorkItemRepository

TOKEN = "t" * 40
AUTH = {"Authorization": f"Bearer {TOKEN}"}


class Work:
    """A computation that blocks until released and records how it was run."""

    def __init__(self) -> None:
        self.started = 0
        self.active = 0
        self.most_active = 0
        self.release = asyncio.Event()

    async def __call__(self) -> int:
        self.started += 1
        mine = self.started
        self.active += 1
        self.most_active = max(self.most_active, self.active)
        try:
            await self.release.wait()
        finally:
            self.active -= 1
        return mine


async def _settle() -> None:
    for _ in range(5):
        await asyncio.sleep(0)


async def test_callers_during_a_run_share_the_next_one() -> None:
    runs, work = SharedRuns(), Work()
    first = asyncio.create_task(runs.run("board", work))
    await _settle()
    later = [asyncio.create_task(runs.run("board", work)) for _ in range(20)]
    await _settle()
    assert work.started == 1
    work.release.set()
    assert await first == 1
    # Never the run that was already under way: it may have read before the caller's change.
    assert await asyncio.gather(*later) == [2] * 20
    assert work.most_active == 1


async def test_a_caller_that_gives_up_does_not_cancel_the_others() -> None:
    runs, work = SharedRuns(), Work()
    gone = asyncio.create_task(runs.run("board", work))
    stays = asyncio.create_task(runs.run("board", work))
    await _settle()
    gone.cancel()
    work.release.set()
    assert await stays == 1


async def test_a_failure_reaches_its_callers_and_the_next_run_starts_fresh() -> None:
    runs = SharedRuns()
    compute = AsyncMock(side_effect=[RuntimeError("locked"), "ok"])
    with pytest.raises(RuntimeError, match="locked"):
        await runs.run("board", compute)
    assert await runs.run("board", compute) == "ok"


async def test_different_keys_do_not_wait_for_each_other() -> None:
    runs, work = SharedRuns(), Work()
    blocked = asyncio.create_task(runs.run("all", work))
    await _settle()
    assert await runs.run("recent", AsyncMock(return_value="ok")) == "ok"
    work.release.set()
    await blocked


async def test_a_stuck_run_does_not_block_the_next_one_forever() -> None:
    runs, work = SharedRuns(patience=0.01), Work()
    stuck = asyncio.create_task(runs.run("board", work))
    await _settle()
    assert await runs.run("board", AsyncMock(return_value="ok")) == "ok"
    work.release.set()
    await stuck


@pytest.fixture
async def console(tmp_path, monkeypatch):
    monkeypatch.setenv("EBI_WORKSPACE_NOTES_FOLDER", str(tmp_path / "empty-vault"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    repo = WorkItemRepository(str(tmp_path / "sessions.db"))
    await repo.init_db()
    api = MagicMock()
    api.default_channel_id = None
    api.lineage_repo = None
    api.session_repo = None
    api.bot.get_channel.return_value = None
    api.bot.cogs = {}
    api._running_thread_ids.return_value = set()
    yield ConsoleServer(api, repo, ConsoleAuthenticator(ConsoleAuthConfig(token=TOKEN)), port=0)
    await sqlite_pool.close_all()


async def test_overlapping_board_requests_read_the_items_at_most_twice(console) -> None:
    real, reads = console.work_repo.list_all, 0

    async def slow_list_all():
        nonlocal reads
        reads += 1
        await asyncio.sleep(0.3)
        return await real()

    console.work_repo.list_all = slow_list_all
    async with TestClient(TestServer(console.app)) as client:

        async def ask() -> int:
            async with client.get("/console/api/board?lang=ja", headers=AUTH) as res:
                assert "items" in await res.json()
                return res.status

        assert await asyncio.gather(*(ask() for _ in range(12))) == [200] * 12
    assert reads <= 2


async def test_callers_of_the_board_items_do_not_share_rows(console) -> None:
    console._compute_board_items = AsyncMock(return_value=[{"id": "n1", "title": "a"}])
    one, two = await asyncio.gather(console._board_items(), console._board_items())
    one[0]["title"] = "changed"
    assert two[0]["title"] == "a"
