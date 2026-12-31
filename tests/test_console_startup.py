"""A Console turn can be stopped before there is a CLI to interrupt."""

from __future__ import annotations

import asyncio
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from claude_discord.console import host as console_host
from claude_discord.console.host import ConsoleSessionHost
from claude_discord.thread_marker import OUTCOME_ERROR, thread_outcome
from tests.console_sessions import FakeSessions, backend_settings, console_storage, settle


@pytest.mark.parametrize("action", ["stop", "interrupt", "timeout"])
async def test_stuck_preparation_releases_the_next_reply(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, action: str
) -> None:
    _, _, repo, frontend = await console_storage(tmp_path)
    entered = asyncio.Event()
    settings = backend_settings()
    run = AsyncMock()
    host = ConsoleSessionHost(
        frontend=frontend,
        session_repo=FakeSessions(),
        backend_factory=MagicMock(),
        backend_settings=settings,
        run_session=run,
    )

    async def blocked(key: int) -> str:
        entered.set()
        await asyncio.Event().wait()
        raise AssertionError("never reached")

    settings.current_backend.side_effect = blocked
    if action == "timeout":
        monkeypatch.setattr(console_host, "STARTUP_TIMEOUT_SECONDS", 0.2, raising=False)
    key = await host.start(external_id="c1", title="t", prompt="first", author="me")
    try:
        async with asyncio.timeout(5):
            await entered.wait()
            state = frontend.live.get(key)
            assert state is not None and state.as_dict()["can_stop"]
            assert "Preparing" in state.activities[-1].title
            settings.current_backend.side_effect = None
            if action == "stop":
                assert (await host.stop(key, "me")).stopped
            if action == "interrupt":
                assert await host.relay(key, "next", "other", interrupt=True) == "interrupted"
            else:
                await settle(host)
                if action == "timeout":
                    assert thread_outcome((await repo.get(key)).name) == OUTCOME_ERROR
                    assert "timed out" in (await repo.history(key, 10))[-1].content
                await host.reply(key, "next", "me")
            await settle(host)
            run.assert_awaited_once()
            assert "next" in run.await_args.args[0].prompt
            assert frontend.live.get(key) is None
    finally:
        for task in host._tasks:
            task.cancel()
        await settle(host, return_exceptions=True)


async def test_stop_during_queue_notice_cannot_leak_a_slot() -> None:
    from claude_discord.cogs._run_helper import _acquire_slot
    from claude_discord.cogs.run_config import RunConfig
    from claude_discord.session_slots import SessionSlotScheduler

    slots = SessionSlotScheduler(1)
    busy = await slots.acquire(1)
    surface = MagicMock(thread_key=2)
    entered = asyncio.Event()

    async def notice(_: object) -> None:
        entered.set()
        await asyncio.Event().wait()

    surface.send_notice = notice
    config = RunConfig(surface=surface, runner=MagicMock(), repo=MagicMock(), prompt="p")
    waiting = asyncio.create_task(_acquire_slot(config, slots))
    async with asyncio.timeout(3):
        await entered.wait()
        slots.release(busy)
        await asyncio.sleep(0)
        waiting.cancel()
        with pytest.raises(asyncio.CancelledError):
            await waiting
    assert not slots.is_running(2)
    assert not slots.is_waiting(2)


async def test_first_event_hands_stop_to_runner_and_ends_startup_deadline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from claude_discord.database.repository import SessionRepository
    from tests.scripted_agent import ScriptedAgent

    db, _, _, frontend = await console_storage(tmp_path)
    running = asyncio.Event()
    finish = asyncio.Event()

    async def work() -> None:
        running.set()
        await finish.wait()

    agent = ScriptedAgent(work)
    factory = MagicMock()
    factory.build.return_value = agent
    host = ConsoleSessionHost(
        frontend=frontend,
        session_repo=SessionRepository(db),
        backend_factory=factory,
        backend_settings=backend_settings(),
    )
    monkeypatch.setattr(console_host, "STARTUP_TIMEOUT_SECONDS", 0.5)
    key = await host.start(external_id="c1", title="t", prompt="first", author="me")
    try:
        async with asyncio.timeout(5):
            await running.wait()
            await asyncio.sleep(0.55)
            assert (await host.stop(key, "me")).stopped
            assert agent.interrupt_requested
    finally:
        finish.set()
        await settle(host)


async def test_waiting_in_the_slot_queue_is_not_a_stalled_startup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A busy relay or a reserved restart can hold a healthy turn far longer than the limit."""
    from claude_discord.cogs import _run_helper
    from claude_discord.database.repository import SessionRepository
    from claude_discord.session_slots import SessionSlotScheduler
    from tests.scripted_agent import ScriptedAgent

    slots = SessionSlotScheduler(1)
    monkeypatch.setattr(_run_helper, "get_session_slots", lambda: slots)
    busy = await slots.acquire(1)
    db, _, repo, frontend = await console_storage(tmp_path)
    ran = asyncio.Event()

    async def work() -> None:
        ran.set()

    factory = MagicMock()
    factory.build.return_value = ScriptedAgent(work)
    host = ConsoleSessionHost(
        frontend=frontend,
        session_repo=SessionRepository(db),
        backend_factory=factory,
        backend_settings=backend_settings(),
    )
    monkeypatch.setattr(console_host, "STARTUP_TIMEOUT_SECONDS", 0.5)
    key = await host.start(external_id="c1", title="t", prompt="first", author="me")
    async with asyncio.timeout(5):
        while not slots.is_waiting(key):
            await asyncio.sleep(0.01)
    await asyncio.sleep(0.8)
    assert slots.is_waiting(key), "still queued, not failed"
    state = frontend.live.get(key)
    assert state is not None and state.as_dict()["can_stop"]
    slots.release(busy)
    async with asyncio.timeout(5):
        await ran.wait()
    await settle(host)
    assert thread_outcome((await repo.get(key)).name) != OUTCOME_ERROR


async def test_an_account_retry_also_ends_the_startup_deadline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The first try can be rejected before any event; the retry must disarm the deadline."""
    from types import SimpleNamespace

    _, _, repo, frontend = await console_storage(tmp_path)
    tries = 0

    async def run(config: object) -> None:
        nonlocal tries
        tries += 1
        if tries == 2:
            if config.startup:  # type: ignore[attr-defined]
                config.startup(None)  # type: ignore[attr-defined]
            await asyncio.sleep(0.6)

    host = ConsoleSessionHost(
        frontend=frontend,
        session_repo=FakeSessions(),
        backend_factory=MagicMock(),
        backend_settings=backend_settings(),
        run_session=run,
    )
    monkeypatch.setattr(
        host, "_finish_account_turn", AsyncMock(return_value=SimpleNamespace(retry=True))
    )
    monkeypatch.setattr(console_host, "STARTUP_TIMEOUT_SECONDS", 0.3)
    key = await host.start(external_id="c1", title="t", prompt="first", author="me")
    await settle(host)
    assert tries == 2
    assert thread_outcome((await repo.get(key)).name) != OUTCOME_ERROR
