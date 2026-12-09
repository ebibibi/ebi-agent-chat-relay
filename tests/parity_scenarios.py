"""Parity scenarios: one capability, written once, run on every rig (ADR-0040, #1841).

A scenario drives the *real* feature code — the wait watcher, the scheduler,
the control-plane API, each frontend's reply path — against a rig and raises
``AssertionError`` when the person on that frontend would not get the result.
The ``scenario`` key of a matrix row names one of these.
"""

from __future__ import annotations

import contextlib
import subprocess
from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiohttp.test_utils import TestClient, TestServer

import claude_discord.cogs.event_investigation as event_investigation_module
import claude_discord.cogs.scheduler as scheduler_module
import claude_discord.cogs.webhook_trigger as webhook_trigger_module
from claude_discord.cogs.auto_upgrade import AutoUpgradeCog, UpgradeConfig
from claude_discord.cogs.event_investigation import EventInvestigationCog, Investigation
from claude_discord.cogs.notification_dispatch import NotificationDispatchCog
from claude_discord.cogs.scheduler import SchedulerCog
from claude_discord.cogs.wait_watcher import WaitWatcherCog
from claude_discord.cogs.webhook_trigger import WebhookTrigger, WebhookTriggerCog
from claude_discord.core_events import event_bus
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


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout.strip()


def _commit(repo: Path, path: str, text: str) -> None:
    (repo / path).parent.mkdir(parents=True, exist_ok=True)
    (repo / path).write_text(text)
    _git(repo, "add", path)
    _git(repo, "commit", "-q", "-m", f"docs: {path}")


async def auto_upgrade(rig: ParityRig, monkeypatch: pytest.MonkeyPatch) -> None:
    """A merge lands upstream; the deployment applies it with no Discord message."""
    root = Path(rig.db_path).parent / "upgrade"
    upstream, checkout = root / "upstream", root / "checkout"
    upstream.mkdir(parents=True)
    _git(upstream, "init", "-q", "-b", "main")
    _git(upstream, "config", "user.email", "t@example.com")
    _git(upstream, "config", "user.name", "t")
    _commit(upstream, "README.md", "v1\n")
    _git(root, "clone", "-q", str(upstream), str(checkout))
    cog = AutoUpgradeCog(
        rig.bot,
        UpgradeConfig(package_name="pkg", working_dir=str(checkout), git_checkout=True),
    )
    await cog.check_upstream()  # the baseline a restart starts from

    _commit(upstream, "docs/new.md", "merged\n")
    outcome = await cog.check_upstream()

    assert outcome is not None, "the upstream check did not run the upgrade"
    assert _git(checkout, "rev-parse", "HEAD") == _git(upstream, "rev-parse", "HEAD"), (
        f"the merge was not applied: {outcome}"
    )


async def external_trigger(rig: ParityRig, monkeypatch: pytest.MonkeyPatch) -> None:
    """``POST /api/events`` fires a configured trigger; its run opens on this frontend."""
    monkeypatch.setattr(webhook_trigger_module, "run_claude_with_config", rig.record_run)
    monkeypatch.setattr(
        webhook_trigger_module, "build_headless_runner", AsyncMock(return_value=MagicMock())
    )
    cog = WebhookTriggerCog(
        rig.bot, MagicMock(), triggers={"🔄 docs-sync": WebhookTrigger(prompt="sync the docs")}
    )
    await cog.cog_load()
    async with _control_plane(rig) as (client, _):
        response = await client.post(
            "/api/events", json={"kind": "trigger", "name": "🔄 docs-sync"}
        )
        body = await response.text()
    assert response.status == 202, f"/api/events refused the trigger: {response.status} {body}"
    await event_bus(rig.bot).drain()

    assert rig.turns, "the trigger opened no conversation"
    turn = rig.turns[-1]
    assert turn.frontend == rig.name, f"the trigger ran on {turn.frontend}"
    assert turn.prompt.startswith("sync the docs")


async def alert_triage(rig: ParityRig, monkeypatch: pytest.MonkeyPatch) -> None:
    """An alert sent to ``POST /api/events`` starts an investigation on this frontend."""
    monkeypatch.setattr(event_investigation_module, "run_claude_with_config", rig.record_run)
    monkeypatch.setattr(
        event_investigation_module, "build_headless_runner", AsyncMock(return_value=MagicMock())
    )
    cog = EventInvestigationCog(rig.bot, runner=MagicMock())
    cog.register(Investigation(kind="alert", title="🔍 {text}", prompt="Investigate: {text}"))
    async with _control_plane(rig) as (client, _):
        response = await client.post("/api/events", json={"kind": "alert", "text": "disk full"})
        body = await response.text()
    assert response.status == 202, f"/api/events refused the alert: {response.status} {body}"
    await event_bus(rig.bot).drain()

    assert rig.turns, "the alert opened no conversation"
    turn = rig.turns[-1]
    assert turn.frontend == rig.name, f"the investigation ran on {turn.frontend}"
    assert turn.prompt == "Investigate: disk full"


async def scheduled_notification(rig: ParityRig, monkeypatch: pytest.MonkeyPatch) -> None:
    """``POST /api/schedule`` for a conversation shows the reminder in it when due."""
    key = await rig.open_conversation("parity: reminder")
    due = (datetime.now() - timedelta(minutes=1)).isoformat(timespec="seconds")
    async with _control_plane(rig) as (client, _):
        response = await client.post(
            "/api/schedule",
            json={"channel_id": key, "message": "parity reminder", "scheduled_at": due},
        )
        body = await response.text()
    assert response.status == 200, f"/api/schedule failed: {response.status} {body}"
    repo = NotificationRepository(rig.db_path)
    await NotificationDispatchCog(rig.bot, repo=repo).dispatch_due()

    seen = await rig.visible_text(key)
    assert any("parity reminder" in text for text in seen), f"not in the conversation: {seen}"


SCENARIOS: dict[str, Scenario] = {
    "reply_resume": reply_resume,
    "wait_resume": wait_resume,
    "scheduled_task": scheduled_task,
    "api_notify": api_notify,
    "auto_upgrade": auto_upgrade,
    "external_trigger": external_trigger,
    "alert_triage": alert_triage,
    "scheduled_notification": scheduled_notification,
}
