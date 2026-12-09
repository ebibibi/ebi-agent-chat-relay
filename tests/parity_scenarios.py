"""Parity scenarios: one capability, written once, run on every rig (ADR-0040, #1841).

A scenario drives the *real* feature code — the wait watcher, the scheduler,
the control-plane API, each frontend's reply path — against a rig and raises
``AssertionError`` when the person on that frontend would not get the result.
The ``scenario`` key of a matrix row names one of these.
"""

from __future__ import annotations

import contextlib
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any
from unittest.mock import MagicMock

import pytest
from aiohttp.test_utils import TestClient, TestServer

import claude_discord.cogs.scheduler as scheduler_module
from claude_discord.cogs.scheduler import SchedulerCog
from claude_discord.cogs.wait_watcher import WaitWatcherCog
from claude_discord.database.notification_repo import NotificationRepository
from claude_discord.database.task_repo import TaskRepository
from claude_discord.database.wait_repo import WaitRepository
from claude_discord.ext.api_server import ApiServer
from claude_discord.waits import ProbeResult, WaitSpec
from tests.parity_rigs import ParityRig, Turn

__all__ = ["SCENARIOS", "Scenario"]

Scenario = Callable[[ParityRig, pytest.MonkeyPatch], Awaitable[None]]

NOW = 1_800_000_000.0


def _only_turn(rig: ParityRig, thread_key: int) -> Turn:
    turns = [t for t in rig.turns if t.thread_key == thread_key]
    assert turns, f"no agent turn ran in conversation {thread_key} (turns: {rig.turns})"
    assert len(turns) == 1, f"expected one turn in {thread_key}, got {turns}"
    return turns[0]


@contextlib.asynccontextmanager
async def _control_plane(rig: ParityRig) -> AsyncIterator[tuple[TestClient, TaskRepository]]:
    """The REST API the agent calls (``CCDB_API_URL``), on the rig's host and database."""
    notifications = NotificationRepository(rig.db_path)
    await notifications.init_db()
    tasks = TaskRepository(rig.db_path)
    await tasks.init_db()
    api = ApiServer(
        repo=notifications,
        bot=rig.bot,
        task_repo=tasks,
        session_repo=rig.sessions,
        host="127.0.0.1",
        port=0,
    )
    api.console_conversations = rig.console_conversations
    client = TestClient(TestServer(api.app))
    await client.start_server()
    try:
        yield client, tasks
    finally:
        await client.close()


async def reply_resume(rig: ParityRig, monkeypatch: pytest.MonkeyPatch) -> None:
    """A person replies in a conversation with a session; the same session continues."""
    key = await rig.open_conversation("parity: reply")
    await rig.sessions.save(key, "parity-session-1", backend="claude", origin=rig.name)

    await rig.reply(key, "please continue")
    await rig.drain()

    turn = _only_turn(rig, key)
    assert "please continue" in turn.prompt
    assert turn.session_id == "parity-session-1", "the reply did not resume the stored session"


async def wait_resume(rig: ParityRig, monkeypatch: pytest.MonkeyPatch) -> None:
    """A registered wait finishes; its conversation runs a turn with the result."""
    key = await rig.open_conversation("parity: wait")
    await rig.sessions.save(key, "parity-session-2", backend="claude", origin=rig.name)
    waits = WaitRepository(rig.db_path)
    await waits.create(
        WaitSpec(
            thread_id=key,
            argv=("gh", "pr", "checks", "1"),
            pending_exit_codes=(8,),
            done_values=(),
            interval_seconds=30,
            timeout_seconds=600,
            label="parity checks",
            note=None,
            cwd=None,
        ),
        now=NOW,
    )

    async def probe(argv: tuple[str, ...], **_: Any) -> ProbeResult:
        return ProbeResult(exit_code=0, output="all green")

    watcher = WaitWatcherCog(rig.bot, waits, probe=probe, clock=lambda: NOW + 60)
    await watcher.tick()
    await watcher.drain()
    await rig.drain()

    turn = _only_turn(rig, key)
    assert "parity checks" in turn.prompt
    assert turn.session_id == "parity-session-2"


async def scheduled_task(rig: ParityRig, monkeypatch: pytest.MonkeyPatch) -> None:
    """A task registered through /api/tasks opens a conversation on this frontend."""
    async with _control_plane(rig) as (client, tasks):
        response = await client.post(
            "/api/tasks",
            json={
                "name": "parity",
                "prompt": "scheduled hello",
                "interval_seconds": 3600,
                "channel_id": rig.parent_id,
            },
        )
        body = await response.text()
        assert response.status == 201, f"/api/tasks refused the task: {response.status} {body}"
        task = await tasks.get((await response.json())["id"])
    assert task is not None

    monkeypatch.setattr(scheduler_module, "run_claude_with_config", rig.record_run)
    cog = SchedulerCog(
        rig.bot,  # type: ignore[arg-type]
        MagicMock(),
        repo=tasks,
        session_repo=rig.sessions,
        frontend=rig.router,
    )
    await cog._run_task(task)

    assert rig.turns, "the scheduled task started no conversation"
    turn = rig.turns[-1]
    assert turn.frontend == rig.name, f"the task opened its conversation on {turn.frontend}"
    assert "scheduled hello" in turn.prompt
    assert await rig.frontend.resolve_surface(turn.thread_key) is not None


async def api_notify(rig: ParityRig, monkeypatch: pytest.MonkeyPatch) -> None:
    """``POST /api/notify`` with a conversation's key shows the message in it."""
    key = await rig.open_conversation("parity: notify")
    async with _control_plane(rig) as (client, _):
        response = await client.post(
            "/api/notify", json={"channel_id": key, "message": "parity notice"}
        )
        body = await response.text()
    assert response.status == 200, f"/api/notify failed: {response.status} {body}"
    seen = await rig.visible_text(key)
    assert any("parity notice" in text for text in seen), f"not in the conversation: {seen}"


SCENARIOS: dict[str, Scenario] = {
    "reply_resume": reply_resume,
    "wait_resume": wait_resume,
    "scheduled_task": scheduled_task,
    "api_notify": api_notify,
}
