"""EventInvestigationCog — an agent investigates alerts and failed jobs (core events).

ADR-0040 stage 2 (#1844). An alert or a failed scheduled job is a core event
(``alert`` / ``job.failed``), not a message in a Discord channel. A channel
watcher is one way to raise it (``examples/ebibot/cogs/alert_responder.py``,
``job_failure_triage.py``); ``POST /api/events`` is another, so the scheduler or a
monitor can report straight to the relay when Discord is off.

Each kind is configured with an :class:`Investigation`: the conversation title,
the prompt and an opening notice, all server-side templates. The event only
fills in values (``{text}``, ``{name}`` and the keys of ``data``); it never
supplies the prompt. A run raised from a Discord message opens its thread under
that message, as the watchers always did; any other source opens a conversation
on the primary frontend.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import string
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

import discord
from discord.ext import commands

from ..core_events import KIND_ALERT, CoreEvent, event_bus, open_event_surface
from ..incident_ledger import alert_grace_seconds, incident_ledger
from ..thread_policy import THREAD_AUTO_ARCHIVE_MINUTES
from ._run_helper import run_claude_with_config
from .headless_backend import (
    backend_factory_from_components,
    backend_settings_from_components,
    build_headless_runner,
)
from .run_config import RunConfig

logger = logging.getLogger(__name__)

__all__ = ["EventInvestigationCog", "Investigation", "register_investigation"]

#: Shown for a template value the event did not carry.
_MISSING = "unknown"
#: Longest value inserted into a prompt; an alert body can be a whole log.
_MAX_VALUE = 8000


@dataclass(frozen=True)
class Investigation:
    """How one kind of event is investigated.

    Attributes:
        kind: The core event kind, e.g. ``"alert"`` or ``"job.failed"``.
        title: Conversation title template.
        prompt: Prompt template for the agent.
        notice: First message posted in the conversation (empty: none).
        discord_mention: Prefix for the notice on Discord only (e.g. an owner
            mention), which would show as raw markup elsewhere.
        defaults: Values used when the event does not carry them.
        prompts: Prompt templates that replace ``prompt`` for events of one
            ``CoreEvent.source``, when what to look at depends on who raised it.
    """

    kind: str
    title: str
    prompt: str
    notice: str = ""
    discord_mention: str = ""
    defaults: Mapping[str, str] = field(default_factory=dict)
    prompts: Mapping[str, str] = field(default_factory=dict)


class _Values(dict[str, Any]):
    def __missing__(self, key: str) -> str:
        return _MISSING


def _render(template: str, values: Mapping[str, Any]) -> str:
    """Fill *template* (server-side) with event values; never re-reads the values."""
    try:
        return string.Formatter().vformat(template, (), _Values(values))
    except (ValueError, IndexError, AttributeError, KeyError):
        logger.warning("Investigation template could not be filled: %r", template[:80])
        return template


def _values(investigation: Investigation, event: CoreEvent) -> dict[str, str]:
    values = dict(investigation.defaults)
    for key, value in event.data.items():
        if isinstance(key, str) and isinstance(value, str | int | float | bool):
            values[key] = str(value)[:_MAX_VALUE]
    values["text"] = event.text[:_MAX_VALUE] or values.get("text", _MISSING)
    values["name"] = event.name or values.get("name", _MISSING)
    return values


def _dedup_key(event: CoreEvent) -> str:
    origin_id = getattr(event.origin, "id", None)
    if origin_id is not None:
        return f"origin:{origin_id}"
    digest = hashlib.sha256(f"{event.kind}\0{event.name}\0{event.text}".encode()).hexdigest()
    return f"{event.kind}:{digest[:16]}"


class EventInvestigationCog(commands.Cog):
    """Start an agent run for each configured kind of core event."""

    def __init__(self, bot: commands.Bot, runner: object, components: object = None) -> None:
        self.bot = bot
        self.runner = runner
        self.components = components
        self._investigations: dict[str, Investigation] = {}
        self._unsubscribe: dict[str, Callable[[], None]] = {}
        self._in_flight: set[str] = set()
        self._active_count = 0

    @property
    def active_count(self) -> int:
        """Runs in progress (DrainAware: a restart waits for them)."""
        return self._active_count

    def register(self, investigation: Investigation) -> None:
        """Handle *investigation.kind* from now on (replacing an earlier config)."""
        kind = investigation.kind
        self._investigations[kind] = investigation
        if kind not in self._unsubscribe:
            self._unsubscribe[kind] = event_bus(self.bot).subscribe(
                kind, self.handle, owner="EventInvestigationCog"
            )

    async def cog_unload(self) -> None:
        for unsubscribe in self._unsubscribe.values():
            unsubscribe()
        self._unsubscribe.clear()

    async def handle(self, event: CoreEvent) -> None:
        """Investigate *event* once, even if it is raised again while running."""
        investigation = self._investigations.get(event.kind)
        if investigation is None:
            return
        if self.runner is None:
            logger.warning("EventInvestigationCog: no runner; %s not investigated", event.kind)
            return
        key = _dedup_key(event)
        if key in self._in_flight:
            logger.info("EventInvestigationCog: %s already being investigated", event.kind)
            return
        self._in_flight.add(key)
        self._active_count += 1
        try:
            if await self._reported_as_incident(event):
                return
            await self._investigate(investigation, event)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("EventInvestigationCog: %s investigation failed", event.kind)
        finally:
            self._active_count -= 1
            self._in_flight.discard(key)

    async def _reported_as_incident(self, event: CoreEvent) -> bool:
        """Whether an ``incident`` notice already covers this alert (#1947).

        A sender that raises an alert over the API may send the same failure as an
        ``incident`` notice right after it; the notice path (key, cooldown, cap)
        investigates it then. Only alerts from outside a chat wait: an alert raised
        from a Discord message answers under that message, as it always did.
        """
        if event.kind != KIND_ALERT or isinstance(event.origin, discord.Message):
            return False
        grace = alert_grace_seconds()
        if grace > 0:
            await asyncio.sleep(grace)
        if not incident_ledger(self.bot).incident_seen(event.text):
            return False
        logger.info("EventInvestigationCog: alert left to its incident notice's thread")
        return True

    async def _investigate(self, investigation: Investigation, event: CoreEvent) -> None:
        values = _values(investigation, event)
        title = _render(investigation.title, values)[:100]
        notice = _render(investigation.notice, values) if investigation.notice else ""
        origin = event.origin
        thread: Any = None
        surface: Any = None
        if isinstance(origin, discord.Message) and isinstance(origin.channel, discord.TextChannel):
            thread = await origin.create_thread(
                name=title, auto_archive_duration=THREAD_AUTO_ARCHIVE_MINUTES
            )
            thread_key = int(thread.id)
            if notice:
                await thread.send(investigation.discord_mention + notice)
        else:
            surface = await open_event_surface(self.bot, title)
            if surface is None:
                logger.warning("EventInvestigationCog: no conversation for %r; skipped", title)
                return
            thread_key = int(surface.thread_key)
            if notice:
                await surface.send_text(notice)
        if event.kind == KIND_ALERT:
            incident_ledger(self.bot).note_alert(event.text, thread_key)
        logger.info(
            "EventInvestigationCog: %s from %s → conversation %d",
            event.kind,
            event.source,
            thread_key,
        )
        components = self.components
        settings = None if components is None else backend_settings_from_components(components)
        factory = None if components is None else backend_factory_from_components(components)
        runner = await build_headless_runner(
            self.runner,  # type: ignore[arg-type]
            factory=factory,
            settings=settings,
            thread_id=thread_key,
        )
        await run_claude_with_config(
            RunConfig(
                thread=thread,
                surface=surface,
                runner=runner,
                prompt=_render(
                    investigation.prompts.get(event.source, investigation.prompt), values
                ),
                session_id=None,
                repo=getattr(self.components, "session_repo", None),
                registry=getattr(self.bot, "session_registry", None),
                lounge_repo=getattr(self.components, "lounge_repo", None),
                backend_settings=settings,
            )
        )


async def register_investigation(
    bot: commands.Bot, runner: object, components: object, investigation: Investigation
) -> EventInvestigationCog:
    """Add *investigation* to the bot's EventInvestigationCog, loading it on first use."""
    cog = bot.get_cog("EventInvestigationCog")
    if not isinstance(cog, EventInvestigationCog):
        cog = EventInvestigationCog(bot, runner, components)
        await bot.add_cog(cog)
    cog.register(investigation)
    return cog
