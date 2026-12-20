"""Tests for preserving the source session across backend changes."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import discord

from claude_discord.backend_settings import BackendSettings
from claude_discord.cogs.backend_command import BackendCommandCog
from claude_discord.database.repository import SessionRecord
from tests.backend_helpers import make_backend_factory

# Sentinel: the thread has no stored session record at all.
_NO_RECORD = object()


def _make_cog(
    settings: BackendSettings, session_backend: str | None | object = _NO_RECORD
) -> BackendCommandCog:
    bot = MagicMock()
    factory = make_backend_factory()
    chat_cog = MagicMock()
    chat_cog.runner = MagicMock()
    chat_cog.runner.model = "sonnet"
    chat_cog.repo = MagicMock()
    chat_cog.repo.delete = AsyncMock(return_value=True)
    record = (
        None
        if session_backend is _NO_RECORD
        else SessionRecord(
            thread_id=42,
            session_id="sess-1",
            working_dir=None,
            model=None,
            origin="discord",
            summary=None,
            created_at="",
            last_used_at="",
            backend=session_backend,  # type: ignore[arg-type]
        )
    )
    chat_cog.repo.get = AsyncMock(return_value=record)
    cog = BackendCommandCog(bot, settings=settings, factory=factory, chat_cog=chat_cog)
    return cog


def _make_thread_interaction(thread_id: int) -> MagicMock:
    interaction = MagicMock()
    thread = MagicMock(spec=discord.Thread)
    thread.id = thread_id
    interaction.channel = thread
    interaction.response = MagicMock()
    interaction.response.send_message = AsyncMock()
    return interaction


class TestBackendCommandPreservesSourceSession:
    """A backend switch retains the old session until its JSONL is handed off."""

    async def test_preserves_session_on_thread_backend_change(self, backend_settings) -> None:
        cog = _make_cog(backend_settings)
        interaction = _make_thread_interaction(thread_id=42)

        # Run /backend codex scope:thread on a thread defaulting to claude.
        await cog.backend_command.callback(cog, interaction, name="codex", scope="thread")

        # The old session ID is the pointer to the file-backed handoff history.
        cog._chat_cog.repo.delete.assert_not_awaited()

    async def test_no_clear_when_backend_is_same(self, backend_settings) -> None:
        # Thread is already on claude.
        await backend_settings.set_backend("claude", thread_id=42)
        cog = _make_cog(backend_settings)
        interaction = _make_thread_interaction(thread_id=42)

        # Setting it to claude again should not wipe the session.
        await cog.backend_command.callback(cog, interaction, name="claude", scope="thread")

        cog._chat_cog.repo.delete.assert_not_awaited()

    async def test_preserves_session_when_switching_back(self, backend_settings) -> None:
        await backend_settings.set_backend("codex", thread_id=42)
        cog = _make_cog(backend_settings)
        interaction = _make_thread_interaction(thread_id=42)

        # Switching back also keeps the source pointer until the next turn.
        await cog.backend_command.callback(cog, interaction, name="claude", scope="thread")

        cog._chat_cog.repo.delete.assert_not_awaited()

    async def test_keeps_session_owned_by_the_target_backend(self, backend_settings) -> None:
        """Switching *to* the backend that minted the stored session keeps it.

        This is the recovery path for a thread whose session was stranded by a
        global backend switch: the Codex rollout is still on disk, so pointing
        the thread back at Codex must resume it, not wipe it.
        """
        cog = _make_cog(backend_settings, session_backend="codex")
        interaction = _make_thread_interaction(thread_id=42)

        await cog.backend_command.callback(cog, interaction, name="codex", scope="thread")

        cog._chat_cog.repo.delete.assert_not_awaited()

    async def test_global_change_does_not_clear_any_thread_session(self, backend_settings) -> None:
        """A global /backend change must not wipe individual threads' sessions
        (they may have explicit thread overrides). It only swaps the default
        runner that fresh threads inherit."""
        cog = _make_cog(backend_settings)
        # No thread in the interaction (global scope by definition).
        interaction = MagicMock()
        interaction.channel = MagicMock()  # NOT a discord.Thread
        # Force not-a-thread by spec-less mock + isinstance check returning False.
        # Easiest: skip channel handling and call with explicit scope.
        interaction.response = MagicMock()
        interaction.response.send_message = AsyncMock()

        await cog.backend_command.callback(cog, interaction, name="codex", scope="global")

        # Global change → no thread session deletes.
        cog._chat_cog.repo.delete.assert_not_awaited()


async def test_explicit_thread_scope_outside_thread_never_changes_global_backend() -> None:
    settings = AsyncMock(spec=BackendSettings)
    cog = _make_cog(settings)
    interaction = _make_thread_interaction(thread_id=42)
    interaction.channel = None

    await cog.backend_command.callback(cog, interaction, name="codex", scope="thread")

    settings.set_backend.assert_not_awaited()
    interaction.response.send_message.assert_awaited_once_with(
        "`scope:thread` requires the command to be run inside a thread.", ephemeral=True
    )
