"""tests/test_alert_responder.py

Unit tests for AlertResponderCog (a Discord watcher that raises ``alert`` events).

All configuration is sourced from environment variables; this test module sets
ALERT_MONITOR_CHANNEL_ID before importing the Cog so module-level constants
are initialised with a known test value.
"""

from __future__ import annotations

import os

# Set required env vars before the module under test is imported, because
# ALERT_CHANNEL_ID and _ALERT_PATTERN are resolved at import time.
os.environ.setdefault("ALERT_MONITOR_CHANNEL_ID", "111111111111111111")

from unittest.mock import AsyncMock, MagicMock  # noqa: E402

import discord  # noqa: E402

from claude_discord.core_events import KIND_ALERT  # noqa: E402
from examples.ebibot.cogs.alert_responder import (  # noqa: E402
    _ALERT_PATTERN,
    ALERT_CHANNEL_ID,
    ALERT_INVESTIGATION,
    AlertResponderCog,
    setup,
)

# Sanity-check: the env var we set above must have been picked up.
assert int(os.environ["ALERT_MONITOR_CHANNEL_ID"]) == ALERT_CHANNEL_ID

_TEST_CHANNEL_ID: int = ALERT_CHANNEL_ID  # type: ignore[assignment]


# ---------------------------------------------------------------------------
# Pattern tests
# ---------------------------------------------------------------------------


class TestAlertPattern:
    def test_warning_emoji_matches(self) -> None:
        assert _ALERT_PATTERN.search("[BlueSky] ⚠️ ch5: Gemini failed")

    def test_plain_message_does_not_match(self) -> None:
        assert not _ALERT_PATTERN.search("[BlueSky] ✅ posted successfully")

    def test_error_without_warning_emoji_does_not_match(self) -> None:
        assert not _ALERT_PATTERN.search("[Agent Pipeline] error: see logs")


# ---------------------------------------------------------------------------
# Discord mock helpers
# ---------------------------------------------------------------------------


def _make_text_channel(channel_id: int) -> MagicMock:
    ch = MagicMock(spec=discord.TextChannel)
    ch.id = channel_id
    ch.create_thread = AsyncMock()
    return ch


def _make_message(
    content: str,
    channel_id: int = _TEST_CHANNEL_ID,
    is_bot: bool = False,
) -> MagicMock:
    msg = MagicMock(spec=discord.Message)
    msg.content = content
    msg.id = 12345
    msg.author = MagicMock()
    msg.author.bot = is_bot
    channel = _make_text_channel(channel_id)
    msg.channel = channel
    mock_thread = AsyncMock(spec=discord.Thread)
    mock_thread.id = 99999
    mock_thread.send = AsyncMock()
    msg.create_thread = AsyncMock(return_value=mock_thread)
    return msg


def _make_cog() -> tuple[AlertResponderCog, MagicMock]:
    bot = MagicMock(spec=discord.ext.commands.Bot)
    bot.user = MagicMock()
    investigations = MagicMock()
    investigations.handle = AsyncMock()
    return AlertResponderCog(bot, investigations), investigations


class TestWatcher:
    async def test_ignores_bot_own_message(self) -> None:
        cog, investigations = _make_cog()
        msg = _make_message("⚠️ alert")
        msg.author = cog.bot.user
        await cog.on_message(msg)
        investigations.handle.assert_not_awaited()

    async def test_ignores_wrong_channel(self) -> None:
        cog, investigations = _make_cog()
        await cog.on_message(_make_message("⚠️ alert", channel_id=1))
        investigations.handle.assert_not_awaited()

    async def test_ignores_non_alert_message(self) -> None:
        cog, investigations = _make_cog()
        await cog.on_message(_make_message("all good"))
        investigations.handle.assert_not_awaited()

    async def test_alert_is_raised_as_a_core_event_handled_in_place(self) -> None:
        cog, investigations = _make_cog()
        msg = _make_message("[BlueSky] ⚠️ ch5: Gemini failed")
        await cog.on_message(msg)
        (event,) = investigations.handle.await_args.args
        assert event.kind == KIND_ALERT
        assert event.text == "[BlueSky] ⚠️ ch5: Gemini failed"
        assert event.origin is msg
        assert event.source == "discord"


class TestInvestigationConfig:
    def test_prompt_takes_the_alert_text(self) -> None:
        assert "{text}" in ALERT_INVESTIGATION.prompt
        assert "{alert_text}" not in ALERT_INVESTIGATION.prompt
        assert ALERT_INVESTIGATION.kind == KIND_ALERT


class TestSetup:
    async def test_registers_the_core_handler_and_the_watcher(self) -> None:
        bot = MagicMock(spec=discord.ext.commands.Bot)
        bot.get_cog = MagicMock(return_value=None)
        bot.add_cog = AsyncMock()
        await setup(bot, MagicMock(), MagicMock())
        added = [call.args[0].__class__.__name__ for call in bot.add_cog.await_args_list]
        assert added == ["EventInvestigationCog", "AlertResponderCog"]
