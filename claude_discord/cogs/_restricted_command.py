"""Shared access policy for commands that control an agent."""

from __future__ import annotations

import discord
from discord.ext import commands


class RestrictedCommandMixin:
    """An unset allowlist permits everyone. An empty allowlist permits nobody."""

    def __init__(self, bot: commands.Bot, allowed_user_ids: set[int] | None) -> None:
        self.bot = bot
        self._allowed_user_ids = allowed_user_ids

    def _is_authorized(self, user_id: int | None) -> bool:
        return self._allowed_user_ids is None or (
            user_id is not None and user_id in self._allowed_user_ids
        )

    async def _refuse_unauthorized(self, interaction: discord.Interaction) -> bool:
        if self._is_authorized(interaction.user.id):
            return False
        await interaction.response.send_message(
            "You don't have permission to use this command.", ephemeral=True
        )
        return True

    @staticmethod
    def _thread_id_or_none(interaction: discord.Interaction) -> int | None:
        channel = interaction.channel
        return channel.id if isinstance(channel, discord.Thread) else None
