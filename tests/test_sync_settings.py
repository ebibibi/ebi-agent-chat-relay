"""Tests for /sync-settings command and thread style switching."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

from claude_discord.commands import CONSOLE, CommandContext
from claude_discord.commands.resume import sync_settings_command

from .session_helpers import channel_interaction, make_record, make_sync_cog, write_cli_session


def _make_cog(cli_sessions_path: str | None = None, *, style: str | None = None):
    settings_repo = MagicMock()
    settings_repo.get = AsyncMock(return_value=style)
    settings_repo.set = AsyncMock()
    cog = make_sync_cog(
        cli_sessions_path=cli_sessions_path,
        settings_repo=settings_repo,
        saved_record=make_record(origin="cli", summary="Test session"),
    )
    # Both paths create the same thread, via the channel or a summary message.
    channel = cog.bot.get_channel.return_value
    summary = MagicMock()
    summary.create_thread = AsyncMock(return_value=channel.create_thread.return_value)
    channel.send = AsyncMock(return_value=summary)
    return cog


class TestSyncSettings:
    """Test /sync-settings command."""

    async def test_shows_current_style_default_channel(self):
        """When no setting is stored, shows 'channel' as current."""
        cog = _make_cog()
        interaction = channel_interaction()
        await cog.sync_settings.callback(cog, interaction)
        call_args = interaction.response.send_message.call_args
        embed = call_args.kwargs.get("embed")
        assert embed is not None
        assert "channel" in embed.description.lower()

    async def test_shows_current_style_message(self):
        """When setting is 'message', shows it."""
        cog = _make_cog(style="message")
        interaction = channel_interaction()
        await cog.sync_settings.callback(cog, interaction)
        call_args = interaction.response.send_message.call_args
        embed = call_args.kwargs.get("embed")
        assert embed is not None
        assert "message" in embed.description.lower()

    async def test_invalid_stored_style_only_falls_back_on_discord(self):
        cog = _make_cog()
        stored = {"sync_thread_style": "legacy", "sync_since_hours": "0", "sync_min_results": "-1"}
        cog.settings_repo.get.side_effect = stored.get
        interaction = channel_interaction()
        await cog.sync_settings.callback(cog, interaction)
        description = interaction.response.send_message.call_args.kwargs["embed"].description
        assert "**Thread style**: channel" in description
        assert "**Since hours**: 0" in description
        assert "**Min results**: 10" in description

        ctx = CommandContext(CONSOLE, None, True, extras={"settings_repo": cog.settings_repo})
        shown = await sync_settings_command(ctx, "")
        assert "Thread style: **legacy**" in shown.text
        assert "Since hours: **no time filter**" in shown.text
        assert "Min results: **10**" in shown.text
        cog.settings_repo.set.assert_not_called()


class TestSyncThreadStyleChannel:
    """Test that sync_sessions uses channel threads when style is 'channel'."""

    async def test_channel_style_uses_create_thread(self, tmp_path):
        """With channel style, should use channel.create_thread() directly."""
        write_cli_session(tmp_path, "aaa11111-1234-5678-9abc-def012345678", "Build the API")

        cog = _make_cog(cli_sessions_path=str(tmp_path))
        interaction = channel_interaction()
        await cog.sync_sessions.callback(cog, interaction)

        channel = cog.bot.get_channel(999)
        # Channel style: should call channel.create_thread, NOT channel.send
        channel.create_thread.assert_called_once()
        # channel.send should NOT be called for the summary message
        # (it's only used in message style)
        channel.send.assert_not_called()

    async def test_message_style_uses_msg_create_thread(self, tmp_path):
        """With message style, should post embed then create thread from it."""
        write_cli_session(tmp_path, "bbb22222-1234-5678-9abc-def012345678", "Fix bug")

        cog = _make_cog(cli_sessions_path=str(tmp_path), style="message")
        interaction = channel_interaction()
        await cog.sync_sessions.callback(cog, interaction)

        channel = cog.bot.get_channel(999)
        # Message style: should call channel.send (embed), then msg.create_thread
        channel.send.assert_called_once()
        summary_msg = channel.send.return_value
        summary_msg.create_thread.assert_called_once()
        # channel.create_thread should NOT be called directly
        channel.create_thread.assert_not_called()
