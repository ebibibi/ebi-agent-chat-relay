"""Shared pytest fixtures for claude_discord tests.

These fixtures are automatically available to all test files in this directory.
Class-level fixtures with the same name take precedence (pytest scoping rules).
"""

from __future__ import annotations

import os
import tempfile
from collections.abc import AsyncIterator
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

from claude_code_core import sqlite_pool
from claude_discord.claude.types import MessageType, StreamEvent
from tests.hang_report import report_if_stuck

# Environment the relay reads for itself. Cleared before every test so the suite
# measures the code's defaults rather than the shell it happens to run in.
# Prefixes rather than a list of names, because a list goes stale the first time
# someone adds a variable and nothing fails until a machine happens to export it.
_RELAY_ENV_PREFIXES = ("CCDB_", "CLAUDE_", "CODEX_", "DISCORD_", "ANTHROPIC_")

# The same, for the handful of variables that predate the CCDB_ prefix and are
# too generic to match on one.
_RELAY_ENV_NAMES = ("API_PORT", "API_SECRET", "API_SECRET_KEY")


@pytest.fixture(autouse=True)
def _isolate_operator_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Run every test against a clean environment, not the operator's shell.

    A developer running the suite on the machine that also runs the bot has the
    deployment's own variables exported. CI does not, so a test that reads one
    passes there and fails locally — or, worse, the other way round: a test
    asserting a default silently measures whatever the host exports, and the
    regression it was written to catch stops being caught on that machine.

    Autouse, so an existing test cannot opt out by forgetting. A test that wants
    a variable sets it with ``monkeypatch.setenv``; autouse fixtures of the same
    scope are set up before explicitly requested ones, so that still wins.
    """
    for name in list(os.environ):
        if name.startswith(_RELAY_ENV_PREFIXES) or name in _RELAY_ENV_NAMES:
            monkeypatch.delenv(name, raising=False)


@pytest.fixture(autouse=True)
def _isolate_operator_statusline(monkeypatch: pytest.MonkeyPatch) -> None:
    """Tests must not execute commands from the operator's real settings file.

    Explicit paths and per-test patches still exercise statusline behavior.
    """
    from claude_discord.discord_ui import statusline

    original = statusline.read_statusline_command
    monkeypatch.setattr(
        statusline,
        "read_statusline_command",
        lambda settings_path=None: original(settings_path) if settings_path else None,
    )


@pytest.fixture(autouse=True)
def _no_anonymize_policy():
    """The policy is process-wide: a test that configures one must not leave it behind."""
    from claude_discord import anonymize_policy

    anonymize_policy.configure(None)
    yield
    anonymize_policy.configure(None)


@pytest.fixture
async def api_db_path() -> AsyncIterator[str]:
    """Give all repositories in a request the same fresh, file-backed database."""
    from claude_discord.database.models import init_db

    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    try:
        await init_db(path)
        yield path
    finally:
        os.unlink(path)


@pytest.fixture
async def api_notifications(api_db_path: str):
    from claude_discord.database.notification_repo import NotificationRepository

    notifications = NotificationRepository(api_db_path)
    await notifications.init_db()
    return notifications


@pytest.fixture
async def settings_repo(tmp_path):
    """One settings-only database scoped to pytest's directory for this test."""
    import aiosqlite

    from claude_discord.database.settings_repo import SettingsRepository

    path = str(tmp_path / "settings.db")
    async with aiosqlite.connect(path) as db:
        await db.execute("CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        await db.commit()
    return SettingsRepository(path)


@pytest.fixture
def backend_settings(settings_repo):
    """Default backend choices with a fresh store, shared within one test."""
    from claude_discord.backend_settings import BackendSettings

    return BackendSettings(
        settings_repo, env_backend="claude", env_model_for_claude="sonnet", env_model_for_codex=""
    )


@pytest.fixture
def thread() -> MagicMock:
    """A MagicMock discord.Thread with send and id set."""
    t = MagicMock(spec=discord.Thread)
    t.id = 12345
    msg = MagicMock(spec=discord.Message)
    msg.edit = AsyncMock()
    t.send = AsyncMock(return_value=msg)
    return t


@pytest.fixture
def runner() -> MagicMock:
    """A MagicMock ClaudeRunner with interrupt() wired up.

    clone() returns the same mock so tests that set runner.run = ...
    keep working after _build_system_context triggers runner.clone().
    """
    r = MagicMock()
    r.interrupt = AsyncMock()
    r.clone = MagicMock(return_value=r)
    return r


@pytest.fixture
def repo() -> MagicMock:
    """A MagicMock SessionRepository with async save/get."""
    r = MagicMock()
    r.save = AsyncMock()
    r.get = AsyncMock(return_value=None)
    return r


@pytest.fixture(autouse=True)
def _patch_build_system_context(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Patch _build_system_context to return None by default.

    The always-on File Delivery injection causes runner.clone() on every run,
    which breaks tests using runner.run = async_gen on a plain MagicMock.
    Tests that need real system context should use @pytest.mark.real_system_context.
    """
    if "real_system_context" in {m.name for m in request.node.iter_markers()}:
        return
    monkeypatch.setattr(
        "claude_discord.cogs._run_helper._build_system_context",
        AsyncMock(return_value=None),
    )


def make_async_gen(events: list[StreamEvent]):
    """Return an async generator factory that yields the given events.

    Usage::

        runner.run = make_async_gen([event1, event2])
        async for e in runner.run("prompt"):
            ...
    """

    async def gen(*args, **kwargs):
        for e in events:
            yield e

    return gen


def simple_events(session_id: str = "sess-1") -> list[StreamEvent]:
    """Return a minimal sequence: SYSTEM + RESULT (no tool use)."""
    return [
        StreamEvent(message_type=MessageType.SYSTEM, session_id=session_id),
        StreamEvent(
            message_type=MessageType.RESULT,
            is_complete=True,
            text="Done.",
            session_id=session_id,
            cost_usd=0.01,
            duration_ms=500,
        ),
    ]


@pytest.fixture(autouse=True)
def _forget_turn_settlement(monkeypatch: pytest.MonkeyPatch):
    """The settler and the stop flag are process-wide, like the policy above (#2789)."""
    from claude_discord import resumption, turn_settlement
    from claude_discord.cogs import _turn_settlement
    from claude_discord.server_shutdown import note_stopping

    def forget() -> None:
        turn_settlement.set_settler(None)
        resumption._until_restart.clear()
        note_stopping(False)

    monkeypatch.setattr(_turn_settlement, "SHUTDOWN_GRACE_SECONDS", 0)
    forget()
    yield
    forget()


@pytest.fixture(autouse=True)
def _forget_human_activity():
    """A message handled by one test must not make another test's restart wait for quiet."""
    from claude_discord.human_activity import reset_human_activity

    reset_human_activity()
    yield
    reset_human_activity()


@pytest.fixture(autouse=True)
def _no_alert_notice_grace(monkeypatch: pytest.MonkeyPatch) -> None:
    """API alerts wait for a matching incident notice (#1947); tests do not wait.

    A test of the wait itself sets ``CCDB_ALERT_NOTICE_GRACE_SECONDS``.
    """
    monkeypatch.setattr("claude_discord.incident_ledger.DEFAULT_ALERT_GRACE_SECONDS", 0)


@pytest.fixture(autouse=True)
async def _close_pooled_connections():
    """Close idle SQLite workers on their own loop before pytest shuts it down."""
    yield
    await sqlite_pool.close_all()


@pytest.fixture(autouse=True)
async def _report_if_stuck(request: pytest.FixtureRequest) -> AsyncIterator[None]:
    """Print what a stuck test is waiting for before faulthandler_timeout ends it."""
    with report_if_stuck(request):
        yield
