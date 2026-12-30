"""Console turns survive a killed process and a clean restart, as Discord turns do.

Console conversations run in ``ConsoleSessionHost``, not in ``ClaudeChatCog``. Only
the cog used to record running turns, so a deployment without Discord lost every one.
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from claude_code_core import sqlite_pool
from claude_discord.cogs.claude_chat import ClaudeChatCog
from claude_discord.console.host import ConsoleSessionHost
from claude_discord.console.server import _inflight_tracker
from claude_discord.crash_recovery import InflightTracker
from claude_discord.database.inflight_repo import InflightTurnRepository
from claude_discord.database.resume_repo import PendingResumeRepository
from claude_discord.main import _save_running_turns
from tests.console_sessions import FakeSessions, backend_settings, console_storage, settle


class _Process:
    """One relay process without Discord: a cog and a Console host over shared storage."""

    def __init__(self, db: str, frontend) -> None:
        self.prompts: list[str] = []
        self.started = asyncio.Event()
        self.finish = asyncio.Event()
        self.bot = MagicMock()
        self.bot.headless = True
        self.resumes = PendingResumeRepository(db)
        self.sessions = FakeSessions()
        self.cog = ClaudeChatCog(
            bot=self.bot, repo=self.sessions, runner=MagicMock(), resume_repo=self.resumes
        )
        self.bot.get_cog.return_value = self.cog
        factory = MagicMock()
        factory.codex_command = "codex"
        self.host = ConsoleSessionHost(
            frontend=frontend,
            session_repo=self.sessions,
            backend_factory=factory,
            backend_settings=backend_settings(),
            run_session=self._run_session,
            inflight=_inflight_tracker(self.bot),
        )
        self.bot.console_sessions = self.host

    async def _run_session(self, config) -> str | None:
        self.prompts.append(config.prompt)
        self.started.set()
        await self.finish.wait()
        return "s1"

    async def start_turn(self, prompt: str) -> int:
        key = await self.host.start(external_id="item:1", title="Plan", prompt=prompt, author="me")
        await asyncio.wait_for(self.started.wait(), 5)
        return key

    async def complete(self) -> None:
        self.finish.set()
        await asyncio.wait_for(settle(self.host), 5)

    async def discard(self) -> None:
        for task in [*self.host._tasks, *self.cog._background_tasks]:
            task.cancel()
        await asyncio.gather(*self.host._tasks, *self.cog._background_tasks, return_exceptions=True)


@pytest.fixture
async def deployment(tmp_path):
    db, _, conversations, frontend = await console_storage(tmp_path)
    processes: list[_Process] = []

    def boot() -> _Process:
        processes.append(_Process(db, frontend))
        return processes[-1]

    async def kill(process: _Process) -> None:
        """SIGKILL: the rows stay exactly as they were, no Python cleanup runs."""
        process.host._inflight = None
        await process.discard()

    yield SimpleNamespace(boot=boot, kill=kill, db=db, conversations=conversations)
    for process in processes:
        await process.discard()


async def _transcript(deployment, key: int) -> str:
    rows = await deployment.conversations.history(key, 50)
    return "\n".join(row.content for row in rows)


async def test_a_console_turn_cut_off_by_a_kill_is_resumed(deployment) -> None:
    dead = deployment.boot()
    key = await dead.start_turn("tidy the notes")
    await deployment.kill(dead)

    alive = deployment.boot()
    await alive.cog.on_ready()
    await asyncio.wait_for(alive.started.wait(), 5)

    assert len(alive.prompts) == 1
    assert "tidy the notes" in alive.prompts[0]
    assert "Check what was already done" in alive.prompts[0]
    assert alive.host.running_threads == {key}
    assert await alive.resumes.get_pending() == []


async def test_a_finished_console_turn_is_not_resumed(deployment) -> None:
    first = deployment.boot()
    await first.start_turn("done soon")
    await first.complete()
    assert first.host.running_threads == set()

    second = deployment.boot()
    await second.cog.on_ready()
    assert second.prompts == [] and not second.host._tasks


async def test_a_clean_shutdown_marks_running_console_turns(deployment) -> None:
    process = deployment.boot()
    key = await process.start_turn("long work")

    await process.cog.cog_unload()

    pending = await process.resumes.get_pending()
    assert [(p.thread_id, p.reason) for p in pending] == [(key, "bot_shutdown")]


async def test_a_resume_the_conversation_asked_for_is_kept(deployment) -> None:
    process = deployment.boot()
    key = await process.start_turn("restart, then verify")
    await process.resumes.mark(key, reason="reserved_restart", resume_prompt="verify the fix")

    await process.cog.cog_unload()

    assert [p.resume_prompt for p in await process.resumes.get_pending()] == ["verify the fix"]


async def test_headless_shutdown_saves_turns_before_the_servers_stop(deployment) -> None:
    """The CLI gets the same SIGTERM, so its turn may end before the cog unloads."""
    process = deployment.boot()
    key = await process.start_turn("long work")

    await _save_running_turns(process.bot)
    await process.complete()
    await process.cog.cog_unload()

    assert [p.thread_id for p in await process.resumes.get_pending()] == [key]


async def test_a_turn_that_keeps_killing_the_process_stops_and_says_so(deployment) -> None:
    process = deployment.boot()
    key = await process.start_turn("eats all memory")
    for _ in range(2):
        await deployment.kill(process)
        process = deployment.boot()
        await process.cog.on_ready()
        await asyncio.wait_for(process.started.wait(), 5)
    await deployment.kill(process)

    last = deployment.boot()
    await last.cog.on_ready()

    assert last.prompts == [] and not last.host._tasks
    assert "stopped unexpectedly" in await _transcript(deployment, key)


async def test_an_old_crash_is_reported_in_the_console(deployment) -> None:
    dead = deployment.boot()
    key = await dead.start_turn("yesterday's work")
    await deployment.kill(dead)
    await sqlite_pool.execute_write(
        deployment.db,
        "UPDATE inflight_turns SET heartbeat_at = datetime('now', 'localtime', '-1 day')",
        (),
    )

    alive = deployment.boot()
    await alive.cog.on_ready()

    assert alive.prompts == []
    assert "stopped unexpectedly" in await _transcript(deployment, key)


def test_the_tracker_is_shared_with_the_cog(tmp_path) -> None:
    tracker = InflightTracker(InflightTurnRepository(str(tmp_path / "x.db")))
    bot = MagicMock()
    bot.get_cog.return_value = SimpleNamespace(inflight=tracker)
    assert _inflight_tracker(bot) is tracker
    bot.get_cog.return_value = None
    assert _inflight_tracker(bot) is None
