"""tests/test_job_failure_triage.py

Unit tests for JobFailureTriageCog.

This Cog monitors the bot-notifications channel for scheduler job failure
embeds (sent via webhook) and auto-creates investigation threads with Claude.
"""

from __future__ import annotations

import os

# Set required env vars before the module under test is imported.
os.environ.setdefault("JOB_TRIAGE_CHANNEL_ID", "222222222222222222")

from unittest.mock import AsyncMock, MagicMock  # noqa: E402

import discord  # noqa: E402

from claude_discord.core_events import KIND_JOB_FAILED  # noqa: E402
from examples.ebibot.cogs.job_failure_triage import (  # noqa: E402
    JOB_FAILURE_INVESTIGATION,
    JOB_TRIAGE_CHANNEL_ID,
    JobFailureTriageCog,
    _extract_failure_info,
    failure_event_data,
)

_TEST_CHANNEL_ID: int = JOB_TRIAGE_CHANNEL_ID  # type: ignore[assignment]


# ---------------------------------------------------------------------------
# Embed creation helpers
# ---------------------------------------------------------------------------


def _make_failure_embed(
    title: str = "Job Failed",
    description: str = "**bluesky_youtube_post** が失敗しました",
    color: int = 0xFF0000,
    job_id: str = "bluesky_youtube_post",
    duration: str = "12.3s",
    schedule: str = "daily_post",
    error: str = "```\nHTTP 429: rate limit exceeded\n```",
) -> discord.Embed:
    embed = discord.Embed(title=title, description=description, color=color)
    embed.add_field(name="Job ID", value=job_id, inline=True)
    embed.add_field(name="Duration", value=duration, inline=True)
    embed.add_field(name="Schedule", value=schedule, inline=True)
    embed.add_field(name="Error", value=error, inline=False)
    embed.set_footer(text="Scheduler v2.0")
    return embed


def _make_timeout_embed(
    job_name: str = "ai_full_maintenance",
    job_id: str = "ai_full_maintenance",
    timeout: str = "600s",
) -> discord.Embed:
    embed = discord.Embed(
        title="Job Timeout",
        description=f"**{job_name}** がタイムアウトしました",
        color=0xFFAA00,
    )
    embed.add_field(name="Job ID", value=job_id, inline=True)
    embed.add_field(name="Timeout", value=timeout, inline=True)
    embed.add_field(name="Schedule", value="daily_maintenance", inline=True)
    embed.set_footer(text="Scheduler v2.0")
    return embed


def _make_success_embed() -> discord.Embed:
    embed = discord.Embed(
        title="Job Completed Successfully",
        description="**goodmorning_collect** が正常に完了しました",
        color=0x00FF00,
    )
    embed.set_footer(text="Scheduler v2.0")
    return embed


# ---------------------------------------------------------------------------
# Discord mock helpers
# ---------------------------------------------------------------------------


def _make_text_channel(channel_id: int) -> MagicMock:
    ch = MagicMock(spec=discord.TextChannel)
    ch.id = channel_id
    return ch


def _make_message(
    embeds: list[discord.Embed] | None = None,
    content: str = "",
    channel_id: int = _TEST_CHANNEL_ID,
    webhook_id: int | None = 123456789,
) -> MagicMock:
    msg = MagicMock(spec=discord.Message)
    msg.content = content
    msg.id = 55555
    msg.embeds = embeds or []
    msg.webhook_id = webhook_id
    msg.author = MagicMock()
    msg.channel = _make_text_channel(channel_id)
    mock_thread = AsyncMock(spec=discord.Thread)
    mock_thread.id = 99999
    mock_thread.send = AsyncMock()
    msg.create_thread = AsyncMock(return_value=mock_thread)
    return msg


# ---------------------------------------------------------------------------
# _extract_failure_info tests
# ---------------------------------------------------------------------------


class TestExtractFailureInfo:
    def test_extracts_job_failed_embed(self) -> None:
        embed = _make_failure_embed()
        info = _extract_failure_info(embed)
        assert info is not None
        assert info["title"] == "Job Failed"
        assert info["job_id"] == "bluesky_youtube_post"
        assert info["job_name"] == "bluesky_youtube_post"
        assert "429" in info["error"]
        assert info["schedule"] == "daily_post"

    def test_extracts_job_timeout_embed(self) -> None:
        embed = _make_timeout_embed()
        info = _extract_failure_info(embed)
        assert info is not None
        assert info["title"] == "Job Timeout"
        assert info["job_id"] == "ai_full_maintenance"

    def test_ignores_success_embed(self) -> None:
        embed = _make_success_embed()
        info = _extract_failure_info(embed)
        assert info is None

    def test_ignores_embed_without_title(self) -> None:
        embed = discord.Embed(description="no title")
        info = _extract_failure_info(embed)
        assert info is None

    def test_extracts_job_name_from_description(self) -> None:
        embed = _make_failure_embed(description="**my_custom_job** が失敗しました")
        info = _extract_failure_info(embed)
        assert info is not None
        assert info["job_name"] == "my_custom_job"

    def test_falls_back_to_job_id_when_no_bold_in_description(self) -> None:
        embed = _make_failure_embed(description="Something went wrong")
        info = _extract_failure_info(embed)
        assert info is not None
        assert info["job_name"] == info["job_id"]


# ---------------------------------------------------------------------------
# The watcher raises job.failed core events
# ---------------------------------------------------------------------------


def _make_cog() -> tuple[JobFailureTriageCog, MagicMock]:
    bot = MagicMock(spec=discord.ext.commands.Bot)
    bot.user = MagicMock()
    investigations = MagicMock()
    investigations.handle = AsyncMock()
    return JobFailureTriageCog(bot, investigations), investigations


class TestWatcher:
    async def test_ignores_wrong_channel(self) -> None:
        cog, investigations = _make_cog()
        await cog.on_message(_make_message([_make_failure_embed()], channel_id=1))
        investigations.handle.assert_not_awaited()

    async def test_ignores_message_without_embeds(self) -> None:
        cog, investigations = _make_cog()
        await cog.on_message(_make_message([]))
        investigations.handle.assert_not_awaited()

    async def test_ignores_success_embed(self) -> None:
        cog, investigations = _make_cog()
        await cog.on_message(_make_message([_make_success_embed()]))
        investigations.handle.assert_not_awaited()

    async def test_ignores_non_webhook_message(self) -> None:
        cog, investigations = _make_cog()
        await cog.on_message(_make_message([_make_failure_embed()], webhook_id=None))
        investigations.handle.assert_not_awaited()

    async def test_failure_is_raised_as_a_core_event(self) -> None:
        cog, investigations = _make_cog()
        msg = _make_message([_make_failure_embed()])
        await cog.on_message(msg)
        (event,) = investigations.handle.await_args.args
        assert event.kind == KIND_JOB_FAILED
        assert event.name == "bluesky_youtube_post"
        assert event.data["job_id"] == "bluesky_youtube_post"
        assert event.data["emoji"] == "🚨"
        assert event.origin is msg

    async def test_timeout_gets_its_own_emoji(self) -> None:
        cog, investigations = _make_cog()
        await cog.on_message(_make_message([_make_timeout_embed()]))
        (event,) = investigations.handle.await_args.args
        assert event.data["emoji"] == "⏰"


class TestInvestigationConfig:
    def test_prompt_names_the_job_fields(self) -> None:
        for key in ("{job_name}", "{job_id}", "{error}", "{schedule}"):
            assert key in JOB_FAILURE_INVESTIGATION.prompt
        assert JOB_FAILURE_INVESTIGATION.kind == KIND_JOB_FAILED

    def test_event_data_adds_the_emoji(self) -> None:
        info = {
            "title": "Job Timeout",
            "job_name": "j",
            "job_id": "j",
            "error": "e",
            "schedule": "s",
        }
        assert failure_event_data(info)["emoji"] == "⏰"
