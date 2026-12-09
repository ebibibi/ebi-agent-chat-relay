"""Discord application commands generated from the shared command registry (#1845).

Most Discord commands are hand-written Cogs: they predate the registry and give
Discord pickers, autocomplete and embeds. A command the registry defines with
``discord_generated=True`` has no such Cog; this one generates it — a slash
command with one optional text argument — so a command added to the registry
reaches Discord without anyone writing Discord code for it.

Authorization is Discord's own ``allowed_user_ids``, exactly as in the
hand-written Cogs: ``None`` means every user who can reach the bot.
"""

from __future__ import annotations

import logging
from typing import Any

import discord
from discord import app_commands
from discord.ext import commands

from ..commands import DISCORD, CommandContext, CommandRegistry, CommandSpec

logger = logging.getLogger(__name__)

__all__ = ["RegistryCommandCog"]

_MAX_MESSAGE = 2000


class RegistryCommandCog(commands.Cog):
    """Registers the registry's ``discord_generated`` commands on the bot's tree."""

    def __init__(
        self,
        bot: commands.Bot,
        *,
        registry: CommandRegistry,
        services: Any = None,
        allowed_user_ids: set[int] | None = None,
    ) -> None:
        self.bot = bot
        self._registry = registry
        self._services = services
        self._allowed_user_ids = allowed_user_ids
        self.generated: list[app_commands.Command[Any, ..., None]] = [
            self._build(spec) for spec in registry.for_frontend(DISCORD)
        ]

    async def cog_load(self) -> None:
        for command in self.generated:
            self.bot.tree.add_command(command, override=True)
        if self.generated:
            logger.info("Generated Discord commands: %s", [c.name for c in self.generated])

    async def cog_unload(self) -> None:
        for command in self.generated:
            self.bot.tree.remove_command(command.name)

    def _is_authorized(self, user_id: int) -> bool:
        return self._allowed_user_ids is None or user_id in self._allowed_user_ids

    def _build(self, spec: CommandSpec) -> app_commands.Command[Any, ..., None]:
        async def callback(interaction: discord.Interaction, args: str | None = None) -> None:
            await self.run(spec, interaction, args or "")

        described = app_commands.describe(args=spec.usage or "Arguments (optional)")(callback)
        return app_commands.Command(
            name=spec.name, description=spec.description[:100], callback=described
        )

    async def run(self, spec: CommandSpec, interaction: discord.Interaction, args: str) -> None:
        channel = interaction.channel
        ctx = CommandContext(
            frontend=DISCORD,
            thread_key=channel.id if isinstance(channel, discord.Thread) else None,
            authorized=self._is_authorized(interaction.user.id),
            services=self._services,
            actor_id=str(interaction.user.id),
        )
        reply = await self._registry.run(spec, ctx, args.strip())
        text = reply.text or "✅"
        if reply.prompt is not None:
            # Generated commands answer; ones that start a turn are hand-written Cogs.
            logger.warning("/%s returned a prompt; Discord does not run it", spec.name)
        await interaction.response.send_message(text[:_MAX_MESSAGE], ephemeral=not reply.ok)
