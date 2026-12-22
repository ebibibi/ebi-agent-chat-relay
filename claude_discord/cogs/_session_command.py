"""Prerequisites for Discord commands that act on a conversation."""

from __future__ import annotations

import discord

from ..database.repository import SessionRecord, SessionRepository


async def require_thread(interaction: discord.Interaction) -> discord.Thread | None:
    thread = interaction.channel
    if isinstance(thread, discord.Thread):
        return thread
    await interaction.response.send_message(
        "This command can only be used in an agent chat thread.", ephemeral=True
    )
    return None


async def require_session(
    interaction: discord.Interaction,
    repo: SessionRepository,
    *,
    missing: str = "No active session found for this thread.",
) -> tuple[discord.Thread, SessionRecord] | None:
    thread = await require_thread(interaction)
    if thread is None:
        return None
    record = await repo.get(thread.id)
    if record is None:
        await interaction.response.send_message(missing, ephemeral=True)
        return None
    return thread, record
