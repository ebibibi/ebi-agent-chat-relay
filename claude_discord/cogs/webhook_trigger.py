"""WebhookTriggerCog — Webhook message → Claude Code task execution.

Generic pattern for triggering Claude Code runs via Discord webhooks.
Useful for CI/CD pipelines (e.g. GitHub Actions → Discord → Claude Code).

A trigger is a core event (ADR-0040): ``trigger`` with the prefix as its name.
The Discord webhook message is one way to raise it; ``POST /api/events`` is
another, and ``upstream_trigger`` fires on the ``upstream.advanced`` event the
auto-upgrade's own check of the upstream branch publishes. Runs raised without
a Discord message open a conversation on the deployment's primary frontend (the
Ebi AI Console when Discord is off).

Security design:
- Only processes messages with a webhook_id (ignores regular users and bots)
- Optional webhook_id allowlist for stricter access control
- Prompts are defined server-side (webhook payload only selects which trigger)
- Per-prefix asyncio.Lock prevents concurrent runs of the same trigger
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

import aiohttp
import discord
from discord.ext import commands

from ..auto_close import KIND_TRIGGER, Closure, close_system_thread
from ..cogs._run_helper import run_claude_with_config
from ..cogs.headless_backend import build_headless_runner
from ..cogs.run_config import RunConfig
from ..concurrency import SessionRegistry
from ..core_events import (
    KIND_TRIGGER as EVENT_TRIGGER,
)
from ..core_events import (
    KIND_UPSTREAM_ADVANCED,
    CoreEvent,
    event_bus,
    open_event_surface,
)
from ..thread_policy import THREAD_AUTO_ARCHIVE_MINUTES

if TYPE_CHECKING:
    from claude_code_core.backend import SessionBackend

    from ..backend_factory import BackendFactory
    from ..backend_settings import BackendSettings

logger = logging.getLogger(__name__)

#: Commit subjects that are not new work for an upstream trigger: its own
#: output and release bookkeeping.
DEFAULT_UPSTREAM_SKIP_PREFIXES: tuple[str, ...] = ("[docs-sync]", "chore: bump version")


@dataclass(frozen=True)
class WebhookTrigger:
    """Configuration for a single webhook trigger.

    Attributes:
        prompt: The Claude Code prompt to execute when triggered.
        working_dir: Override ClaudeRunner's working directory.
        timeout: Override ClaudeRunner's timeout in seconds.
        allowed_tools: Override ClaudeRunner's allowed tools list.
        dangerously_skip_permissions: Whether to skip Claude Code permission checks.
    """

    prompt: str
    working_dir: str | None = None
    timeout: int = 300
    allowed_tools: list[str] | None = None
    dangerously_skip_permissions: bool = True
    permission_mode: str | None = None


class WebhookTriggerCog(commands.Cog):
    """Cog that executes Claude Code tasks in response to Discord webhook messages.

    Each trigger is identified by a message prefix (e.g. "🔄 docs-sync").
    The prompt is defined server-side — the webhook only selects which trigger to fire.

    Args:
        bot: The Discord bot instance.
        runner: Base ClaudeRunner to clone for each trigger execution.
        triggers: Mapping of prefix string → WebhookTrigger configuration.
        allowed_webhook_ids: Optional set of allowed Discord webhook IDs.
            If None, all webhooks are accepted.
        channel_ids: Optional set of channel IDs to listen in.
            If None, listens in all channels.
        upstream_trigger: Prefix of the trigger to fire when the upstream branch
            gains commits (the ``upstream.advanced`` core event). None (default)
            ignores that event.
        upstream_skip_prefixes: Commit subject prefixes that are not new work;
            a range made only of them does not fire ``upstream_trigger``.
    """

    def __init__(
        self,
        bot: commands.Bot,
        runner: SessionBackend,
        triggers: dict[str, WebhookTrigger],
        allowed_webhook_ids: set[int] | None = None,
        channel_ids: set[int] | None = None,
        registry: SessionRegistry | None = None,
        backend_factory: BackendFactory | None = None,
        backend_settings: BackendSettings | None = None,
        upstream_trigger: str | None = None,
        upstream_skip_prefixes: tuple[str, ...] = DEFAULT_UPSTREAM_SKIP_PREFIXES,
    ) -> None:
        if upstream_trigger is not None and upstream_trigger not in triggers:
            raise ValueError(f"upstream_trigger {upstream_trigger!r} is not one of the triggers")
        self.bot = bot
        self.runner = runner
        self.triggers = triggers
        self.allowed_webhook_ids = allowed_webhook_ids
        self.channel_ids = channel_ids
        self._registry = registry or getattr(bot, "session_registry", None)
        self._backend_factory = backend_factory
        self._backend_settings = backend_settings
        self._locks: dict[str, asyncio.Lock] = {prefix: asyncio.Lock() for prefix in triggers}
        self._active_count: int = 0
        self._upstream_trigger = upstream_trigger
        self._upstream_skip_prefixes = upstream_skip_prefixes
        self._unsubscribe: list[Callable[[], None]] = []

    async def cog_load(self) -> None:
        """Take ``trigger`` (and, when configured, ``upstream.advanced``) core events."""
        bus = event_bus(self.bot)
        self._unsubscribe.append(
            bus.subscribe(
                EVENT_TRIGGER,
                self.handle_trigger_event,
                owner="WebhookTriggerCog",
                accepts=lambda event: event.name in self.triggers,
            )
        )
        if self._upstream_trigger is not None:
            self._unsubscribe.append(
                bus.subscribe(
                    KIND_UPSTREAM_ADVANCED,
                    self.handle_upstream_advanced,
                    owner=f"WebhookTriggerCog ({self._upstream_trigger})",
                )
            )

    async def cog_unload(self) -> None:
        for unsubscribe in self._unsubscribe:
            unsubscribe()
        self._unsubscribe.clear()

    @property
    def active_count(self) -> int:
        """Number of currently running webhook-triggered Claude sessions."""
        return self._active_count

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        """Handle incoming messages, filtering for webhook triggers."""
        if not message.webhook_id:
            return

        if (
            self.allowed_webhook_ids is not None
            and message.webhook_id not in self.allowed_webhook_ids
        ):
            return

        if self.channel_ids is not None and message.channel.id not in self.channel_ids:
            return

        content = message.content.strip()
        matched_prefix: str | None = None
        matched_trigger: WebhookTrigger | None = None

        for prefix, trigger in self.triggers.items():
            if content == prefix or content.startswith(prefix):
                matched_prefix = prefix
                matched_trigger = trigger
                break

        if matched_prefix is None or matched_trigger is None:
            return

        logger.info(
            "Webhook trigger matched: prefix=%r, webhook_id=%d",
            matched_prefix,
            message.webhook_id,
        )
        # The webhook is one way to raise the core event; handled in place so the
        # thread opens under the message and the reaction lands on it.
        await self.handle_trigger_event(
            CoreEvent(kind=EVENT_TRIGGER, name=matched_prefix, source="discord", origin=message)
        )

    async def handle_trigger_event(self, event: CoreEvent) -> None:
        """Run the trigger ``event.name``: the ``trigger`` core event.

        ``event.text`` is appended to the server-side prompt as context (the
        sender selects a trigger and may describe what happened; it never
        replaces the prompt).
        """
        trigger = self.triggers.get(event.name)
        if trigger is None:
            logger.warning("WebhookTriggerCog: no trigger %r", event.name)
            return
        origin = event.origin if isinstance(event.origin, discord.Message) else None
        lock = self._locks[event.name]
        if lock.locked():
            if origin is not None:
                await origin.reply(f"⏳ `{event.name}` is already running. Skipping.")
            else:
                logger.info("WebhookTriggerCog: %r is already running; skipped", event.name)
            return
        async with lock:
            if origin is not None:
                await self._execute_trigger(origin, event.name, trigger)
            else:
                await self._execute_on_surface(event.name, trigger, _context(event))

    async def handle_upstream_advanced(self, event: CoreEvent) -> None:
        """Fire ``upstream_trigger`` for new upstream commits that are not its own."""
        prefix = self._upstream_trigger
        if prefix is None:
            return
        subjects = [str(s) for s in event.data.get("subjects", ())]
        skip = self._upstream_skip_prefixes
        work = [s for s in subjects if not (skip and s.startswith(skip))]
        if not work:
            logger.info("Upstream moved with only skipped commits; %r not fired", prefix)
            return
        listed = "\n".join(f"- {s}" for s in work)
        text = (
            f"Range: `{event.data.get('old_sha')}..{event.data.get('new_sha')}`. "
            f"Analyse this range rather than only the last commit.\n{listed}"
        )
        await self.handle_trigger_event(
            CoreEvent(kind=EVENT_TRIGGER, name=prefix, text=text, source=event.source)
        )

    async def _execute_on_surface(self, prefix: str, trigger: WebhookTrigger, context: str) -> None:
        """Run *trigger* in a new conversation on the primary frontend."""
        surface = await open_event_surface(self.bot, prefix)
        if surface is None:
            logger.warning("WebhookTriggerCog: %r not run: no conversation could be opened", prefix)
            return
        thread_key = int(surface.thread_key)
        logger.info("WebhookTriggerCog: running %r in conversation %s", prefix, thread_key)
        runner = await self._build_runner(thread_key, trigger)
        self._active_count += 1
        try:
            session_id = await run_claude_with_config(
                RunConfig(
                    surface=surface,
                    runner=runner,
                    repo=None,
                    prompt=trigger.prompt + context,
                    session_id=None,
                    status=None,
                    registry=self._registry,
                    backend_settings=self._backend_settings,
                )
            )
        finally:
            self._active_count -= 1
        if session_id:
            await _close_if_allowed(thread_key, prefix)
        else:
            logger.warning("WebhookTriggerCog: the %r run ended without a session", prefix)

    async def _build_runner(self, thread_id: int, trigger: WebhookTrigger) -> SessionBackend:
        return await build_headless_runner(
            self.runner,
            factory=self._backend_factory,
            settings=self._backend_settings,
            thread_id=thread_id,
            working_dir=trigger.working_dir,
            timeout_seconds=trigger.timeout,
            allowed_tools=trigger.allowed_tools,
            permission_mode=trigger.permission_mode,
            dangerously_skip_permissions=trigger.dangerously_skip_permissions,
        )

    async def _execute_trigger(
        self,
        message: discord.Message,
        prefix: str,
        trigger: WebhookTrigger,
    ) -> None:
        """Execute a matched trigger via Claude Code."""
        thread = await message.create_thread(
            name=prefix[:100],
            auto_archive_duration=THREAD_AUTO_ARCHIVE_MINUTES,
        )

        runner = await self._build_runner(thread.id, trigger)

        self._active_count += 1
        try:
            session_id = await run_claude_with_config(
                RunConfig(
                    thread=thread,
                    runner=runner,
                    repo=None,
                    prompt=trigger.prompt,
                    session_id=None,
                    status=None,
                    registry=self._registry,
                    backend_settings=self._backend_settings,
                )
            )

            if session_id:
                await _close_if_allowed(thread.id, prefix)
            reaction = "✅" if session_id else "❌"
            try:
                await message.add_reaction(reaction)
            except (discord.HTTPException, aiohttp.ClientError):
                logger.debug("Discord client closed before completion reaction", exc_info=True)
            except RuntimeError as exc:
                if str(exc) != "Session is closed":
                    raise
                logger.debug("Discord session closed before completion reaction", exc_info=True)
        finally:
            self._active_count -= 1


def _context(event: CoreEvent) -> str:
    """What the sender said happened, appended to the server-side prompt."""
    text = event.text.strip()
    if not text:
        return ""
    return f"\n\n## What triggered this run ({event.source})\n\n{text[:8000]}\n"


async def _close_if_allowed(thread_id: int, prefix: str) -> None:
    """Close a finished trigger thread when the operator enabled it (#1753).

    A trigger fires on every merge, so its threads would otherwise pile up as
    completion candidates. ccdb still keeps the thread open while it has an
    active wait or an open decision request; a failed run never gets here.
    """
    await close_system_thread(
        thread_id,
        Closure(kind=KIND_TRIGGER, reason=f"the `{prefix}` run finished"),
    )
