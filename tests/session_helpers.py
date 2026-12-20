"""Test data and Discord doubles for session management commands."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import discord

from claude_discord.database.repository import SessionRecord


def make_record(
    *,
    thread_id: int = 100,
    session_id: str = "abc-123",
    origin: str = "discord",
    summary: str | None = "Fix login bug",
    working_dir: str | None = "/home/user",
    model: str | None = "sonnet",
    context_window: int | None = None,
    context_used: int | None = None,
    last_used_at: str = "2026-02-19 11:00:00",
) -> SessionRecord:
    return SessionRecord(
        thread_id=thread_id,
        session_id=session_id,
        working_dir=working_dir,
        model=model,
        origin=origin,
        summary=summary,
        context_window=context_window,
        context_used=context_used,
        created_at="2026-02-19 10:00:00",
        last_used_at=last_used_at,
    )


def channel_interaction() -> MagicMock:
    interaction = MagicMock(spec=discord.Interaction)
    interaction.channel = MagicMock(spec=discord.TextChannel)
    interaction.response = MagicMock()
    interaction.response.send_message = AsyncMock()
    interaction.response.defer = AsyncMock()
    interaction.followup = MagicMock()
    interaction.followup.send = AsyncMock()
    return interaction


def make_session_repo() -> MagicMock:
    repo = MagicMock()
    repo.get = AsyncMock(return_value=None)
    repo.list_all = AsyncMock(return_value=[])
    repo.get_by_session_id = AsyncMock(return_value=None)
    return repo


def make_sync_cog(
    *,
    cli_sessions_path: str | None = None,
    settings_repo: MagicMock | None = None,
    saved_record: SessionRecord | None = None,
):
    from claude_discord.cogs.session_manage import SessionManageCog

    bot = MagicMock()
    bot.channel_id = 999
    channel = MagicMock(spec=discord.TextChannel)
    channel.id = bot.channel_id
    thread = MagicMock(spec=discord.Thread)
    thread.id = 50000
    thread.send = AsyncMock()
    channel.create_thread = AsyncMock(return_value=thread)
    bot.get_channel = MagicMock(return_value=channel)

    repo = make_session_repo()
    repo.save = AsyncMock(return_value=saved_record if saved_record is not None else make_record())
    return SessionManageCog(
        bot=bot,
        repo=repo,
        cli_sessions_path=cli_sessions_path,
        settings_repo=settings_repo,
    )


def write_cli_session(
    directory: Path,
    session_id: str,
    content: str,
    *,
    cwd: str = "/home/user/project",
    timestamp: str = "2026-02-19T10:00:00.000Z",
) -> None:
    event = {
        "type": "user",
        "isMeta": False,
        "sessionId": session_id,
        "cwd": cwd,
        "timestamp": timestamp,
        "message": {"role": "user", "content": content},
    }
    (directory / f"{session_id}.jsonl").write_text(json.dumps(event) + "\n", encoding="utf-8")
