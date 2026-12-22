"""Tests for BackendCommandCog.effort_command (/effort).

Covers per-backend persistence, backend-appropriate validation (Claude's four
levels vs Codex's wider set), and thread vs global scope.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import discord

from tests.backend_helpers import make_backend_command


def _thread_interaction(thread_id: int) -> MagicMock:
    interaction = MagicMock()
    thread = MagicMock(spec=discord.Thread)
    thread.id = thread_id
    interaction.channel = thread
    interaction.response = MagicMock()
    interaction.response.send_message = AsyncMock()
    return interaction


def _channel_interaction() -> MagicMock:
    interaction = MagicMock()
    interaction.channel = MagicMock()  # not a discord.Thread
    interaction.response = MagicMock()
    interaction.response.send_message = AsyncMock()
    return interaction


class TestEffortCommand:
    async def test_set_codex_effort_global(self, backend_settings) -> None:
        await backend_settings.set_backend("codex")
        cog, _ = make_backend_command(backend_settings)
        interaction = _channel_interaction()

        await cog.effort_command.callback(cog, interaction, level="xhigh", scope="global")

        assert await backend_settings.current_effort("codex") == "xhigh"
        interaction.response.send_message.assert_awaited_once()

    async def test_codex_rejects_unknown_level(self, backend_settings) -> None:
        await backend_settings.set_backend("codex")
        cog, _ = make_backend_command(backend_settings)
        interaction = _channel_interaction()

        await cog.effort_command.callback(cog, interaction, level="extreme", scope="global")

        assert await backend_settings.current_effort("codex") is None
        msg = interaction.response.send_message.await_args.args[0]
        assert "Unknown effort" in msg

    async def test_codex_accepts_the_top_levels_of_the_current_generation(
        self, backend_settings
    ) -> None:
        """GPT-5.6 and GPT-6 added `max`/`ultra`; rejecting them hides the model's ceiling."""
        await backend_settings.set_backend("codex")
        cog, _ = make_backend_command(backend_settings)

        await cog.effort_command.callback(
            cog, _channel_interaction(), level="ultra", scope="global"
        )

        assert await backend_settings.current_effort("codex") == "ultra"

    async def test_claude_accepts_max(self, backend_settings) -> None:
        cog, _ = make_backend_command(backend_settings)
        interaction = _channel_interaction()

        await cog.effort_command.callback(cog, interaction, level="max", scope="global")

        assert await backend_settings.current_effort("claude") == "max"

    async def test_claude_accepts_xhigh(self, backend_settings) -> None:
        """Current Claude models and the Claude Code CLI take xhigh between high and max."""
        cog, _ = make_backend_command(backend_settings)
        interaction = _channel_interaction()

        await cog.effort_command.callback(cog, interaction, level="xhigh", scope="global")

        assert await backend_settings.current_effort("claude") == "xhigh"

    async def test_thread_scope_persists_per_thread(self, backend_settings) -> None:
        await backend_settings.set_backend("codex", thread_id=77)
        cog, _ = make_backend_command(backend_settings)
        interaction = _thread_interaction(77)

        await cog.effort_command.callback(cog, interaction, level="low", scope="thread")

        assert await backend_settings.current_effort("codex", thread_id=77) == "low"
        assert await backend_settings.current_effort("codex") is None  # global untouched

    async def test_level_is_normalized_lowercase(self, backend_settings) -> None:
        await backend_settings.set_backend("codex")
        cog, _ = make_backend_command(backend_settings)
        interaction = _channel_interaction()

        await cog.effort_command.callback(cog, interaction, level="HIGH", scope="global")

        assert await backend_settings.current_effort("codex") == "high"

    async def test_show_current_when_level_omitted(self, backend_settings) -> None:
        await backend_settings.set_backend("codex")
        await backend_settings.set_effort("codex", "high")
        cog, _ = make_backend_command(backend_settings)
        interaction = _channel_interaction()

        await cog.effort_command.callback(cog, interaction, level=None, scope=None)

        msg = interaction.response.send_message.await_args.args[0]
        assert "high" in msg
