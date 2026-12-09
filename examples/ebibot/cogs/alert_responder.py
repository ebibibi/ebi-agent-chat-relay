"""alert_responder.py — generic alert-monitoring Cog (example custom Cog)

Handles the ``alert`` core event (ADR-0040): an agent investigates and reports
the root cause in a conversation. A Discord channel watcher raises the event for
messages matching a configurable regex pattern; ``POST /api/events`` raises it
without Discord.

Configuration (environment variables):
    ALERT_MONITOR_CHANNEL_ID  Channel ID to monitor. Without it no channel is
                              watched; alerts still arrive via POST /api/events.
    ALERT_MONITOR_PATTERN     Regex pattern that triggers investigation.
                              Default: "⚠️"
    ALERT_MONITOR_PROMPT      Prompt template passed to Claude Code.
                              Use {alert_text} as a placeholder for the
                              triggering message. Default: a simple English
                              template asking Claude to investigate and report.
    DISCORD_OWNER_ID          (optional) User ID to @-mention in the thread.

Detection criteria:
    - Message is in the monitored channel
    - Message author is not the bot itself
    - Message content matches ALERT_MONITOR_PATTERN
    - The same message is not already being investigated
"""

from __future__ import annotations

import logging
import os
import re

import discord
from discord.ext import commands

from claude_discord.cogs.event_investigation import (
    EventInvestigationCog,
    Investigation,
    register_investigation,
)
from claude_discord.core_events import KIND_ALERT, CoreEvent

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Configuration — all sourced from environment variables
# ---------------------------------------------------------------------------

_raw_channel_id = os.environ.get("ALERT_MONITOR_CHANNEL_ID", "")
ALERT_CHANNEL_ID: int | None = int(_raw_channel_id) if _raw_channel_id else None

_raw_pattern = os.environ.get("ALERT_MONITOR_PATTERN", r"⚠️")
_ALERT_PATTERN = re.compile(_raw_pattern)

_DEFAULT_INVESTIGATION_PROMPT = """\
The following automated alert was received. Please investigate the root cause.

## Alert

```
{alert_text}
```

Investigate the cause, implement a fix if possible, and report your findings \
(root cause summary, what was fixed, PR URL if applicable) in this thread.
"""

_INVESTIGATION_PROMPT = os.environ.get("ALERT_MONITOR_PROMPT", _DEFAULT_INVESTIGATION_PROMPT)


# ---------------------------------------------------------------------------
# Cog
# ---------------------------------------------------------------------------

ALERT_INVESTIGATION = Investigation(
    kind=KIND_ALERT,
    title="🔍 Investigation: {short}",
    prompt=_INVESTIGATION_PROMPT.replace("{alert_text}", "{text}"),
    notice="🔍 Alert detected. The agent is investigating the root cause...",
    discord_mention=(
        f"<@{os.environ['DISCORD_OWNER_ID']}> " if os.environ.get("DISCORD_OWNER_ID") else ""
    ),
)


class AlertResponderCog(commands.Cog):
    """Watches a Discord channel and raises each matching message as an ``alert`` event."""

    def __init__(self, bot: commands.Bot, investigations: EventInvestigationCog) -> None:
        self.bot = bot
        self.investigations = investigations

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        """Check each incoming message; start investigation if it matches."""
        if message.author == self.bot.user:
            return
        if ALERT_CHANNEL_ID is None or message.channel.id != ALERT_CHANNEL_ID:
            return
        if not _ALERT_PATTERN.search(message.content):
            return
        # Handled in place so the thread opens under the alert message.
        await self.investigations.handle(
            CoreEvent(
                kind=KIND_ALERT,
                text=message.content,
                data={"short": message.content[:50]},
                source="discord",
                origin=message,
            )
        )


async def setup(bot: commands.Bot, runner: object, components: object) -> None:
    """Entry point called by the custom Cog loader.

    The ``alert`` core event is handled with or without Discord (``POST
    /api/events`` with ``{"kind": "alert", "text": "..."}``); the channel watcher
    is one more way to raise it.
    """
    investigations = await register_investigation(bot, runner, components, ALERT_INVESTIGATION)
    if ALERT_CHANNEL_ID is None:
        logger.info(
            "AlertResponderCog: ALERT_MONITOR_CHANNEL_ID is not set — no channel is watched; "
            "alerts arrive through POST /api/events only."
        )
        return

    await bot.add_cog(AlertResponderCog(bot, investigations))
    logger.info(
        "AlertResponderCog loaded — monitoring channel %d for pattern %r",
        ALERT_CHANNEL_ID,
        _raw_pattern,
    )
