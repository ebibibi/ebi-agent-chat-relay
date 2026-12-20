"""Tests for /upgrade slash command on AutoUpgradeCog.

TDD: write tests first, then implement.

The slash command should:
- Create a thread in the current channel and run the same upgrade pipeline
- Respect upgrade_approval / restart_approval config flags
- Be a no-op when slash_command_enabled=False in UpgradeConfig
- Reply ephemerally when upgrade is already running
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import discord
from discord.ext import commands

from claude_discord.cogs.auto_upgrade import AutoUpgradeCog, UpgradeConfig
from tests.subprocess_helpers import mock_subprocess


def _make_bot() -> MagicMock:
    bot = MagicMock(spec=commands.Bot)
    bot.cogs = {}
    bot.user = MagicMock()
    bot.user.id = 1
    return bot


def _make_config(slash_command_enabled: bool = True, **kwargs) -> UpgradeConfig:
    defaults = {
        "package_name": "claude-code-discord-bridge",
        "trigger_prefix": "🔄 upgrade",
        "working_dir": "/tmp",
    }
    defaults.update(kwargs)
    return UpgradeConfig(slash_command_enabled=slash_command_enabled, **defaults)


def _make_interaction(channel_id: int = 777) -> MagicMock:
    interaction = MagicMock(spec=discord.Interaction)
    interaction.response = MagicMock()
    interaction.response.send_message = AsyncMock()
    interaction.response.defer = AsyncMock()
    # Channel that supports thread creation
    channel = MagicMock(spec=discord.TextChannel)
    channel.id = channel_id
    thread = MagicMock(spec=discord.Thread)
    thread.send = AsyncMock()
    channel.create_thread = AsyncMock(return_value=thread)
    interaction.channel = channel
    return interaction


class TestUpgradeSlashCommandDisabled:
    async def test_disabled_by_default(self):
        """slash_command_enabled defaults to False — safe by default."""
        config = UpgradeConfig(package_name="foo")
        assert config.slash_command_enabled is False

    async def test_command_responds_ephemerally_when_disabled(self):
        """When slash_command_enabled=False, command sends ephemeral error."""
        bot = _make_bot()
        config = _make_config(slash_command_enabled=False)
        cog = AutoUpgradeCog(bot=bot, config=config)
        interaction = _make_interaction()

        await cog.upgrade_command.callback(cog, interaction)

        call_args = interaction.response.send_message.call_args
        assert call_args.kwargs.get("ephemeral") is True


class TestUpgradeSlashCommandEnabled:
    async def test_creates_thread_and_runs_upgrade(self):
        """When enabled, /upgrade creates a thread and runs the pipeline."""
        bot = _make_bot()
        config = _make_config(slash_command_enabled=True)
        cog = AutoUpgradeCog(bot=bot, config=config)
        interaction = _make_interaction()

        with mock_subprocess() as spawn:
            await cog.upgrade_command.callback(cog, interaction)

        spawn.return_value.communicate.assert_awaited()
        # Thread should have been created in the channel
        interaction.channel.create_thread.assert_awaited_once()

    async def test_already_running_sends_ephemeral(self):
        """When upgrade is already running, sends ephemeral 'already in progress' message."""
        bot = _make_bot()
        config = _make_config(slash_command_enabled=True)
        cog = AutoUpgradeCog(bot=bot, config=config)
        interaction = _make_interaction()

        # Simulate lock already held
        await cog._lock.acquire()
        try:
            await cog.upgrade_command.callback(cog, interaction)
        finally:
            cog._lock.release()

        call_args = interaction.response.send_message.call_args
        assert call_args.kwargs.get("ephemeral") is True

    async def test_defers_response_before_long_operation(self):
        """Slash command should defer() so Discord doesn't time out."""
        bot = _make_bot()
        config = _make_config(slash_command_enabled=True)
        cog = AutoUpgradeCog(bot=bot, config=config)
        interaction = _make_interaction()

        with mock_subprocess():
            await cog.upgrade_command.callback(cog, interaction)

        interaction.response.defer.assert_awaited_once()

    async def test_thread_name_uses_trigger_prefix(self):
        """The created thread should use trigger_prefix as the name."""
        bot = _make_bot()
        config = _make_config(slash_command_enabled=True, trigger_prefix="🔄 my-bot-upgrade")
        cog = AutoUpgradeCog(bot=bot, config=config)
        interaction = _make_interaction()

        with mock_subprocess():
            await cog.upgrade_command.callback(cog, interaction)

        call_args = interaction.channel.create_thread.call_args
        assert "🔄 my-bot-upgrade" in call_args.kwargs.get("name", "")


class TestUpgradeSlashCommandFromThread:
    """Tests for /upgrade invoked from inside a Discord thread."""

    def _make_thread_interaction(self) -> MagicMock:
        """Return an interaction where channel is a Thread whose parent is a TextChannel."""
        parent = MagicMock(spec=discord.TextChannel)
        parent_thread = MagicMock(spec=discord.Thread)
        parent_thread.send = AsyncMock()
        parent.create_thread = AsyncMock(return_value=parent_thread)

        thread_channel = MagicMock(spec=discord.Thread)
        thread_channel.parent = parent

        interaction = MagicMock(spec=discord.Interaction)
        interaction.response = MagicMock()
        interaction.response.send_message = AsyncMock()
        interaction.response.defer = AsyncMock()
        interaction.channel = thread_channel
        return interaction

    async def test_creates_thread_in_parent_channel_when_invoked_from_thread(self):
        """When /upgrade is run inside a thread, the upgrade thread is created in the parent."""
        bot = _make_bot()
        config = _make_config(slash_command_enabled=True)
        cog = AutoUpgradeCog(bot=bot, config=config)
        interaction = self._make_thread_interaction()

        with mock_subprocess():
            await cog.upgrade_command.callback(cog, interaction)

        # Thread created in the parent channel, not in the sub-thread
        interaction.channel.parent.create_thread.assert_awaited_once()

    async def test_defers_response_from_thread(self):
        """Command defers even when invoked from a thread (no timeout)."""
        bot = _make_bot()
        config = _make_config(slash_command_enabled=True)
        cog = AutoUpgradeCog(bot=bot, config=config)
        interaction = self._make_thread_interaction()

        with mock_subprocess():
            await cog.upgrade_command.callback(cog, interaction)

        interaction.response.defer.assert_awaited_once()

    async def test_unsupported_channel_type_sends_ephemeral_error(self):
        """Non-text, non-thread channels return an ephemeral error."""
        bot = _make_bot()
        config = _make_config(slash_command_enabled=True)
        cog = AutoUpgradeCog(bot=bot, config=config)

        interaction = MagicMock(spec=discord.Interaction)
        interaction.response = MagicMock()
        interaction.response.send_message = AsyncMock()
        interaction.channel = MagicMock(spec=discord.VoiceChannel)  # unsupported

        await cog.upgrade_command.callback(cog, interaction)

        call_args = interaction.response.send_message.call_args
        assert call_args.kwargs.get("ephemeral") is True


class TestUpgradeSlashCommandConfig:
    async def test_slash_command_enabled_field_exists(self):
        """UpgradeConfig should have slash_command_enabled field."""
        config = UpgradeConfig(
            package_name="test",
            slash_command_enabled=True,
        )
        assert config.slash_command_enabled is True

    async def test_slash_command_enabled_false_by_default(self):
        """slash_command_enabled defaults to False for backward compatibility."""
        config = UpgradeConfig(package_name="test")
        assert config.slash_command_enabled is False
