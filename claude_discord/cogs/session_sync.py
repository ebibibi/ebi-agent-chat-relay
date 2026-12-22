"""CLI session sync utilities for importing sessions as Discord threads.

Extracted from SessionManageCog to keep the Cog thin.  The Cog calls
these functions; the actual thread-creation and message-posting logic
lives here so it can be tested independently of Discord slash commands.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass

import discord

from ..database.repository import SessionRepository
from ..discord_ui.embeds import COLOR_INFO
from ..session_sync import (
    THREAD_STYLE_CHANNEL,
    THREAD_STYLE_MESSAGE,
    CliSession,
    extract_recent_messages,
    scan_cli_sessions,
)
from ..thread_policy import THREAD_AUTO_ARCHIVE_MINUTES

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class SyncResult:
    """Outcome of a sync-sessions run."""

    total_found: int
    imported: int
    skipped: int


def _session_embed(session: CliSession, *, thread_name: str | None = None) -> discord.Embed:
    """Parent messages show a short directory. Standalone threads include full context."""
    on_parent = thread_name is not None
    title = thread_name[:80] if thread_name is not None else "Imported CLI Session"
    description = f"```\nclaude --resume {session.session_id}\n```"
    if not on_parent:
        description = (
            "This thread is linked to a Claude Code CLI session.\n"
            "Reply here to continue the conversation.\n\n" + description
        )
    embed = discord.Embed(
        title=f"\U0001f5a5\ufe0f {title}", description=description, color=COLOR_INFO
    )
    if session.working_dir:
        directory = session.working_dir.rsplit("/", 1)[-1] if on_parent else session.working_dir
        embed.add_field(
            name="Directory" if on_parent else "Working Directory",
            value=f"`{directory}`",
            inline=True,
        )
    if session.timestamp:
        embed.add_field(name="Created", value=session.timestamp[:10], inline=True)
    embed.set_footer(text=f"Session: {session.session_id[:8]}...")
    return embed


async def create_sync_thread(
    channel: discord.TextChannel,
    cli_session: CliSession,
    thread_name: str,
    style: str,
) -> discord.Thread:
    """Create a thread using the configured style.

    - channel: Creates a standalone thread in the Threads panel.
    - message: Posts a summary embed, then creates a thread from it.
    """
    name = f"\U0001f5a5 {thread_name}"
    if style == THREAD_STYLE_MESSAGE:
        summary_msg = await channel.send(embed=_session_embed(cli_session, thread_name=thread_name))
        return await summary_msg.create_thread(
            name=name,
            auto_archive_duration=THREAD_AUTO_ARCHIVE_MINUTES,
        )

    # Default: channel thread
    return await channel.create_thread(
        name=name,
        type=discord.ChannelType.public_thread,
        auto_archive_duration=THREAD_AUTO_ARCHIVE_MINUTES,
    )


async def post_recent_messages(
    thread: discord.Thread,
    cli_sessions_path: str,
    session_id: str,
) -> None:
    """Post recent conversation messages inside the thread for context."""
    recent = await asyncio.to_thread(
        extract_recent_messages,
        cli_sessions_path,
        session_id,
        count=6,
        max_content_len=500,
    )
    if not recent:
        return

    # Split into chunks that fit Discord's 2000 char limit
    chunk = ""
    for msg in recent:
        speaker = "You" if msg.role == "user" else "Claude"
        line = f"**{speaker}:** {msg.content}"
        candidate = f"{chunk}\n\n{line}" if chunk else line
        if len(candidate) > 1900:
            if chunk:
                await thread.send(chunk)
            chunk = line[:1900]
        else:
            chunk = candidate
    if chunk:
        await thread.send(chunk)


async def sync_cli_sessions(
    *,
    cli_sessions_path: str,
    channel: discord.TextChannel,
    repo: SessionRepository,
    thread_style: str,
    since_hours: int,
    min_results: int,
) -> SyncResult:
    """Scan CLI sessions and import them as Discord threads.

    Returns a SyncResult with counts of found/imported/skipped sessions.
    """
    # Run CPU/IO-heavy scan in a thread to avoid blocking the event loop
    cli_sessions = await asyncio.to_thread(
        scan_cli_sessions,
        cli_sessions_path,
        since_hours=since_hours,
        min_results=min_results,
    )

    imported = 0
    skipped = 0

    for cli_session in cli_sessions:
        # Check if already tracked
        existing = await repo.get_by_session_id(cli_session.session_id)
        if existing:
            skipped += 1
            continue

        thread_name = (cli_session.summary or cli_session.session_id)[:100]

        # Create thread based on configured style
        thread = await create_sync_thread(channel, cli_session, thread_name, thread_style)

        # Save to DB
        await repo.save(
            thread_id=thread.id,
            session_id=cli_session.session_id,
            working_dir=cli_session.working_dir,
            origin="cli",
            summary=cli_session.summary,
        )

        if thread_style == THREAD_STYLE_CHANNEL:
            await thread.send(embed=_session_embed(cli_session))

        # Post recent conversation messages for context
        await post_recent_messages(thread, cli_sessions_path, cli_session.session_id)

        imported += 1

    return SyncResult(
        total_found=len(cli_sessions),
        imported=imported,
        skipped=skipped,
    )
